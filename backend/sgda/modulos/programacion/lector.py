from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, BinaryIO

import openpyxl
import xlrd
from sqlalchemy.orm import Session

from sgda.core.errores import DatosInvalidos
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.programacion import dominio, servicio

_FIRMA_XLS = b"\xd0\xcf\x11\xe0"
_FIRMA_XLSX = b"PK"

_COLUMNAS = {
    "cama": ("CAMA",),
    "numero_ingreso": ("INGRESO",),
    "historia_clinica": ("HISTORIA",),
    "nombre": ("NOMBRE DEL PACIENTE", "NOMBRE"),
    "edad": ("EDAD",),
    "fecha_ingreso": ("FECHA/ING", "FECHA ING", "FECHA DE INGRESO"),
    "especialidad": ("ESPECIALIDAD",),
}
_NOMBRES_VISIBLES = {
    "cama": "CAMA",
    "numero_ingreso": "INGRESO",
    "historia_clinica": "HISTORIA",
    "nombre": "NOMBRE DEL PACIENTE",
    "edad": "EDAD",
    "fecha_ingreso": "FECHA/ING",
    "especialidad": "ESPECIALIDAD",
}
_FECHA_HORA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?")
_TITULO_SECCION = re.compile(r"^([A-Z0-9]{2,10})\s+(\S.*)$")
_NUMERO_FINAL = re.compile(r"(\d+)\s*$")


@dataclass
class PacienteLeido:
    numero_fila: int
    datos: dict[str, Any]


@dataclass
class SeccionLeida:
    codigo: str
    nombre: str
    declarados: int | None = None
    pacientes: list[PacienteLeido] = field(default_factory=list)


@dataclass
class CensoLeido:
    generado_en: datetime
    secciones: list[SeccionLeida]
    total_declarado: int

    def filas(self) -> list[dict[str, Any]]:
        return [
            {
                **p.datos,
                "numero_fila": p.numero_fila,
                "seccion_codigo": s.codigo,
                "seccion_nombre": s.nombre,
                "generado_en": self.generado_en.isoformat(timespec="minutes"),
            }
            for s in self.secciones
            for p in s.pacientes
        ]


def _rechazo(mensaje: str) -> DatosInvalidos:
    return DatosInvalidos({"archivo": mensaje}, mensaje=mensaje)


def _nombrado(nombre: str | None) -> str:
    return f"«{nombre}»" if nombre else "el archivo"


def _leer_xls(contenido: bytes) -> list[list[Any]]:
    libro = xlrd.open_workbook(file_contents=contenido)
    hoja = libro.sheet_by_index(0)
    filas = []
    for i in range(hoja.nrows):
        fila = []
        for j in range(hoja.ncols):
            celda = hoja.cell(i, j)
            if celda.ctype == xlrd.XL_CELL_DATE:
                fila.append(xlrd.xldate_as_datetime(celda.value, libro.datemode))
            elif celda.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                fila.append(None)
            else:
                fila.append(celda.value)
        filas.append(fila)
    return filas


def _leer_xlsx(contenido: bytes) -> list[list[Any]]:
    libro = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    try:
        hoja = libro.worksheets[0]
        return [list(fila) for fila in hoja.iter_rows(values_only=True)]
    finally:
        libro.close()


def _leer_csv(contenido: bytes) -> list[list[Any]]:
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("latin-1")
    primera = next((linea for linea in texto.splitlines() if linea.strip()), "")
    delimitador = ";" if primera.count(";") > primera.count(",") else ","
    return [
        [c if c != "" else None for c in fila]
        for fila in csv.reader(io.StringIO(texto), delimiter=delimitador)
    ]


def tabla_desde_bytes(contenido: bytes, nombre: str | None = None) -> list[list[Any]]:
    try:
        if contenido.startswith(_FIRMA_XLS):
            return _leer_xls(contenido)
        if contenido.startswith(_FIRMA_XLSX):
            return _leer_xlsx(contenido)
        return _leer_csv(contenido)
    except (xlrd.XLRDError, UnicodeDecodeError, ValueError, KeyError, OSError) as error:
        raise _rechazo(
            f"No se pudo leer {_nombrado(nombre)}: el archivo no es un Excel o está dañado."
        ) from error


def leer_tabla(ruta: str | Path) -> list[list[Any]]:
    ruta = Path(ruta)
    return tabla_desde_bytes(ruta.read_bytes(), ruta.name)


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    return re.sub(r"\s+", " ", str(valor)).strip()


def _no_vacias(fila: list[Any]) -> list[tuple[int, str]]:
    return [(j, _texto(v)) for j, v in enumerate(fila) if _texto(v)]


def _fecha_hora(valor: Any) -> datetime | None:
    if isinstance(valor, datetime):
        return valor.replace(second=0, microsecond=0)
    encontrada = _FECHA_HORA.search(_texto(valor))
    if not encontrada:
        return None
    dia, mes, anio, hora, minuto = encontrada.groups()
    try:
        return datetime(int(anio), int(mes), int(dia), int(hora or 0), int(minuto or 0))
    except ValueError:
        return None


def _ubicar_encabezado(
    tabla: list[list[Any]], nombre_archivo: str | None
) -> tuple[int, dict[str, int]]:
    for i, fila in enumerate(tabla):
        textos = {j: dominio.normalizar_texto(t) for j, t in _no_vacias(fila)}
        if "CAMA" not in textos.values() or not any(
            t.startswith("HISTORIA") for t in textos.values()
        ):
            continue
        columnas: dict[str, int] = {}
        for campo, opciones in _COLUMNAS.items():
            for j, texto in textos.items():
                if any(texto == o or texto.startswith(o + " ") for o in opciones):
                    columnas.setdefault(campo, j)
                    break
        faltan = [_NOMBRES_VISIBLES[c] for c in _COLUMNAS if c not in columnas]
        if faltan:
            raise _rechazo(
                f"No se pudo leer {_nombrado(nombre_archivo)}: falta la columna «{faltan[0]}»."
            )
        return i, columnas
    raise _rechazo(
        f"No se pudo leer {_nombrado(nombre_archivo)}: no se encontró la fila de columnas "
        "(CAMA, INGRESO, HISTORIA…)."
    )


def _generado_en(tabla: list[list[Any]], hasta: int, nombre_archivo: str | None) -> datetime:
    for fila in tabla[:hasta]:
        for valor in fila:
            fecha = _fecha_hora(valor)
            if fecha is not None and (isinstance(valor, datetime) or ":" in _texto(valor)):
                return fecha
    raise _rechazo(
        f"No se pudo leer {_nombrado(nombre_archivo)}: "
        "el encabezado no trae la fecha y hora del censo."
    )


def _cantidad(no_vacias: list[tuple[int, str]]) -> int | None:
    for _, texto in reversed(no_vacias):
        encontrado = _NUMERO_FINAL.search(texto)
        if encontrado:
            return int(encontrado.group(1))
    return None


def _datos_paciente(fila: list[Any], columnas: dict[str, int]) -> dict[str, Any]:
    def celda(campo: str) -> Any:
        j = columnas[campo]
        return fila[j] if j < len(fila) else None

    fecha = _fecha_hora(celda("fecha_ingreso"))
    return {
        "cama": _texto(celda("cama")),
        "numero_ingreso": _texto(celda("numero_ingreso")),
        "historia_clinica": _texto(celda("historia_clinica")),
        "nombre": _texto(celda("nombre")),
        "edad": _texto(celda("edad")),
        "fecha_ingreso": fecha.isoformat(timespec="minutes")
        if fecha
        else _texto(celda("fecha_ingreso")),
        "especialidad": _texto(celda("especialidad")),
    }


def leer_censo(ruta: str | Path) -> CensoLeido:
    ruta = Path(ruta)
    return censo_desde_tabla(leer_tabla(ruta), ruta.name)


def censo_desde_tabla(tabla: list[list[Any]], nombre: str | None = None) -> CensoLeido:
    inicio, columnas = _ubicar_encabezado(tabla, nombre)
    generado_en = _generado_en(tabla, inicio, nombre)

    secciones: list[SeccionLeida] = []
    abierta: SeccionLeida | None = None
    total: int | None = None
    for i, fila in enumerate(tabla[inicio + 1 :], start=inicio + 2):
        no_vacias = _no_vacias(fila)
        if not no_vacias:
            continue
        primero = dominio.normalizar_texto(no_vacias[0][1])
        if primero.startswith("CANTIDAD PACIENTES"):
            cantidad = _cantidad(no_vacias)
            if cantidad is None:
                raise _rechazo(f"La fila {i} dice «CANTIDAD PACIENTES» pero no trae el número.")
            if abierta is not None:
                abierta.declarados = cantidad
                abierta = None
            else:
                total = cantidad
            continue
        titulo = _TITULO_SECCION.match(primero) if len(no_vacias) == 1 else None
        if titulo and any(c.isdigit() for c in titulo.group(1)):
            if abierta is not None:
                raise _rechazo(
                    f"Falta la fila «CANTIDAD PACIENTES» de la sección {abierta.nombre} "
                    f"antes de la fila {i}."
                )
            abierta = SeccionLeida(
                codigo=titulo.group(1),
                nombre=_texto(no_vacias[0][1])[len(titulo.group(1)) :].strip(),
            )
            secciones.append(abierta)
            continue
        datos = _datos_paciente(fila, columnas)
        if not datos["cama"] or not datos["historia_clinica"]:
            continue
        if abierta is None:
            raise _rechazo(f"La fila {i} tiene un paciente que no está debajo de ninguna sección.")
        abierta.pacientes.append(PacienteLeido(numero_fila=i, datos=datos))

    if abierta is not None:
        raise _rechazo(f"Falta la fila «CANTIDAD PACIENTES» de la sección {abierta.nombre}.")
    for seccion in secciones:
        if seccion.declarados != len(seccion.pacientes):
            raise _rechazo(
                f"El censo dice {seccion.declarados} pacientes en {seccion.nombre} "
                f"y se leyeron {len(seccion.pacientes)}."
            )
    leidos = sum(len(s.pacientes) for s in secciones)
    if total is None:
        raise _rechazo("Falta el total final «CANTIDAD PACIENTES» del censo.")
    if total != leidos:
        raise _rechazo(f"El censo dice {total} pacientes en total y se leyeron {leidos}.")
    if not secciones:
        raise _rechazo(f"No se pudo leer {_nombrado(nombre)}: no trae ninguna sección.")
    return CensoLeido(generado_en=generado_en, secciones=secciones, total_declarado=total)


def _a_utc(local: datetime) -> datetime:
    return local.replace(tzinfo=ZONA_LOCAL).astimezone(UTC).replace(tzinfo=None)


class LectorCenso:
    subtipos: tuple[str, ...] = ()
    campos_requeridos: tuple[str, ...] = ()

    def __init__(self, tipo: str, area: str) -> None:
        self.tipo = tipo
        self.area = area

    def permiso_cargar(self, subtipo: str | None) -> str:
        return servicio.PERMISO_CARGAR

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        return {}

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> cargas.Lectura:
        try:
            censo = censo_desde_tabla(tabla_desde_bytes(flujo.read()))
        except DatosInvalidos as error:
            raise cargas.ArchivoIlegible(error.mensaje) from error
        return cargas.Lectura(
            filas=[
                cargas.FilaLeida(
                    numero_fila=fila["numero_fila"],
                    datos=fila,
                    seccion=f"{fila['seccion_codigo']} {fila['seccion_nombre']}",
                )
                for fila in censo.filas()
            ],
            generado_en=_a_utc(censo.generado_en),
        )

    def validar(
        self, db: Session, carga: cargas.ContextoCarga, fila: cargas.FilaLeida
    ) -> cargas.ResultadoFila:
        observaciones = [
            cargas.ObservacionDetectada(
                tipo="error",
                campo=o["campo"],
                que_corregir=o["mensaje"],
                valor_archivo=str(fila.datos.get(o["campo"]) or "") or None,
            )
            for o in dominio.validar_fila_censo(fila.datos)
        ]
        return cargas.ResultadoFila(
            observaciones=observaciones,
            vinculos=servicio.vinculos_de_fila_censo(db, fila.datos),
        )

    def aplicar(
        self,
        db: Session,
        carga: cargas.ContextoCarga,
        filas: Sequence[cargas.FilaParaAplicar],
    ) -> cargas.ResultadoAplicacion:
        return cargas.ResultadoAplicacion(filas_aplicadas=0)

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        return {}


LECTORES_CENSO = (
    LectorCenso("censo_hospitalizacion", "hospitalizacion"),
    LectorCenso("censo_urgencias", "urgencias"),
)


_ETIQUETA_SECCION = re.compile(r"^TRIANGULO\s*:?\s*(.*)$")
_ETIQUETAS_PACIENTE = {
    "CAMA": "cama",
    "PACIENTE": "paciente",
    "AREA DE SERVICIO": "area_servicio",
    "FECHA": "fecha",
}
_COLUMNAS_DIETA = {
    "DIETA": "dieta_texto",
    "OBSERVACIONES": "observaciones_texto",
    "RESTRICCIONES": "restricciones",
}


@dataclass
class RegistroLeido:
    numero_fila: int
    registro: int
    ordenada_texto: str
    dieta_texto: str = ""
    observaciones_texto: str = ""
    restricciones: str = ""


@dataclass
class PacienteDeLista:
    numero_fila: int
    cama: str = ""
    paciente: str = ""
    area_servicio: str = ""
    registros: list[RegistroLeido] = field(default_factory=list)


@dataclass
class SeccionDeLista:
    codigo: str
    nombre: str
    pacientes: list[PacienteDeLista] = field(default_factory=list)


@dataclass
class ListaLeida:
    secciones: list[SeccionDeLista]

    def filas(self) -> list[dict[str, Any]]:
        filas = []
        for seccion in self.secciones:
            for paciente in seccion.pacientes:
                for registro in paciente.registros:
                    ordenada = dominio.fecha_de_orden(registro.ordenada_texto)
                    filas.append(
                        {
                            "numero_fila": registro.numero_fila,
                            "seccion_codigo": seccion.codigo,
                            "seccion_nombre": seccion.nombre,
                            "cama": paciente.cama,
                            "paciente": paciente.paciente,
                            "area_servicio": paciente.area_servicio,
                            "registro": registro.registro,
                            "ordenada_en": ordenada.isoformat(timespec="minutes")
                            if ordenada
                            else None,
                            "ordenada_texto": registro.ordenada_texto,
                            "dieta_texto": registro.dieta_texto,
                            "observaciones_texto": registro.observaciones_texto,
                            "restricciones": registro.restricciones,
                        }
                    )
        return filas


def _texto_celda(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    renglones = [re.sub(r"[ \t]+", " ", r).strip() for r in str(valor).splitlines()]
    return "\n".join(r for r in renglones if r)


def _etiqueta(texto: str) -> str:
    return dominio.normalizar_texto(texto).rstrip(":").strip()


def _valor_tras_etiqueta(fila: list[Any], columna: int) -> str:
    for valor in fila[columna + 1 :]:
        texto = _texto_celda(valor)
        if texto:
            return texto
    return ""


def _pares_etiqueta_valor(fila: list[Any]) -> list[tuple[str, str]]:
    pares = []
    for j, valor in enumerate(fila):
        campo = _ETIQUETAS_PACIENTE.get(_etiqueta(_texto_celda(valor)))
        if campo is None:
            continue
        siguiente = ""
        for otro in fila[j + 1 :]:
            texto = _texto_celda(otro)
            if not texto:
                continue
            if _ETIQUETAS_PACIENTE.get(_etiqueta(texto)) is None:
                siguiente = texto
            break
        pares.append((campo, siguiente))
    return pares


def _columnas_de_dieta(fila: list[Any]) -> dict[str, int] | None:
    columnas = {}
    for j, valor in enumerate(fila):
        nombre = _COLUMNAS_DIETA.get(_etiqueta(_texto_celda(valor)))
        if nombre:
            columnas[nombre] = j
    return columnas if "dieta_texto" in columnas else None


def leer_lista_dinamica(ruta: str | Path) -> ListaLeida:
    ruta = Path(ruta)
    return lista_desde_tabla(leer_tabla(ruta), ruta.name)


def lista_desde_tabla(tabla: list[list[Any]], nombre: str | None = None) -> ListaLeida:
    secciones: list[SeccionDeLista] = []
    seccion: SeccionDeLista | None = None
    paciente: PacienteDeLista | None = None
    columnas: dict[str, int] | None = None
    esperando_valores = False

    for i, fila in enumerate(tabla, start=1):
        celdas = [(j, _texto_celda(v)) for j, v in enumerate(fila) if _texto_celda(v)]
        if not celdas:
            continue
        primera_columna, primer_texto = celdas[0]
        etiqueta = _etiqueta(primer_texto)

        encabezado = _ETIQUETA_SECCION.match(etiqueta)
        if encabezado:
            resto = encabezado.group(1) or _etiqueta(_valor_tras_etiqueta(fila, primera_columna))
            titulo = _TITULO_SECCION.match(resto)
            if not titulo or not any(c.isdigit() for c in titulo.group(1)):
                raise _rechazo(
                    f"La fila {i} dice «TRIANGULO» pero no trae el código de la sección."
                )
            seccion = SeccionDeLista(codigo=titulo.group(1), nombre=titulo.group(2).strip())
            secciones.append(seccion)
            paciente, esperando_valores = None, False
            continue

        pares = _pares_etiqueta_valor(fila)
        if pares:
            for campo, valor in pares:
                if campo == "cama":
                    if seccion is None:
                        raise _rechazo(
                            f"La fila {i} tiene una cama que no está debajo de ningún «TRIANGULO»."
                        )
                    paciente = PacienteDeLista(numero_fila=i, cama=valor)
                    seccion.pacientes.append(paciente)
                elif paciente is None:
                    raise _rechazo(f"La fila {i} dice «{primer_texto}» antes de la cama.")
                elif campo == "fecha":
                    paciente.registros.append(
                        RegistroLeido(
                            numero_fila=i,
                            registro=len(paciente.registros) + 1,
                            ordenada_texto=valor,
                        )
                    )
                else:
                    setattr(paciente, campo, valor)
            esperando_valores = False
            continue

        nuevas = _columnas_de_dieta(fila)
        if nuevas:
            columnas, esperando_valores = nuevas, True
            if paciente is not None and not paciente.registros:
                paciente.registros.append(
                    RegistroLeido(numero_fila=i, registro=1, ordenada_texto="")
                )
            continue

        if esperando_valores and paciente is not None and columnas:
            registro = paciente.registros[-1]
            registro.numero_fila = i
            for nombre_campo, j in columnas.items():
                setattr(registro, nombre_campo, _texto_celda(fila[j]) if j < len(fila) else "")
            esperando_valores = False

    if not secciones:
        raise _rechazo(f"No se pudo leer {_nombrado(nombre)}: no trae ninguna fila «TRIANGULO».")
    for seccion_leida in secciones:
        for paciente_leido in seccion_leida.pacientes:
            if not paciente_leido.cama:
                raise _rechazo(f"La fila {paciente_leido.numero_fila} tiene «Cama» sin número.")
            if not paciente_leido.registros:
                raise _rechazo(
                    f"La cama {paciente_leido.cama} de {seccion_leida.nombre} no trae dieta."
                )
    return ListaLeida(secciones=secciones)


for _lector in LECTORES_CENSO:
    cargas.registrar_lector(_lector)


@dataclass
class _ContextoLista:
    carga_id: int
    fecha: date
    franja_id: int
    diccionario: dict[str, dominio.Termino]
    censo: servicio.CensoDeReferencia | None


class LectorDinamica:
    subtipos: tuple[str, ...] = ()
    campos_requeridos: tuple[str, ...] = ("fecha_servicio", "franja_id")

    def __init__(self, tipo: str, area: str) -> None:
        self.tipo = tipo
        self.area = area

    def permiso_cargar(self, subtipo: str | None) -> str:
        return servicio.PERMISO_CARGAR

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        fecha = campos.get("fecha_servicio")
        franja_id = campos.get("franja_id")
        if fecha is None or franja_id is None:
            return {}
        if servicio.franja_de_pacientes(db, franja_id, fecha) is None:
            return {"franja_id": "Elige una franja de pacientes de ese día (desayuno, almuerzo…)."}
        return {}

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> cargas.Lectura:
        try:
            lista = lista_desde_tabla(tabla_desde_bytes(flujo.read()))
        except DatosInvalidos as error:
            raise cargas.ArchivoIlegible(error.mensaje) from error
        return cargas.Lectura(
            filas=[
                cargas.FilaLeida(
                    numero_fila=fila["numero_fila"],
                    datos=fila,
                    seccion=f"{fila['seccion_codigo']} {fila['seccion_nombre']}",
                )
                for fila in lista.filas()
            ]
        )

    def _preparar(self, db: Session, carga: cargas.ContextoCarga) -> _ContextoLista:
        cache = db.info.setdefault("_contexto_dinamica", {})
        clave = (self.tipo, carga.carga_id)
        if clave in cache:
            return cache[clave]
        fecha = carga.fecha_servicio or carga.campos.get("fecha_servicio")
        franja_id = carga.franja_id or carga.campos.get("franja_id")
        corte = servicio.corte_de_franja(db, franja_id, fecha)
        contexto = _ContextoLista(
            carga_id=carga.carga_id,
            fecha=fecha,
            franja_id=franja_id,
            diccionario=dominio.diccionario_de(servicio.diccionario_activo(db, fecha)),
            censo=servicio.censo_de_referencia(db, self.area, corte),
        )
        cache[clave] = contexto
        return contexto

    def validar(
        self, db: Session, carga: cargas.ContextoCarga, fila: cargas.FilaLeida
    ) -> cargas.ResultadoFila:
        contexto = self._preparar(db, carga)
        datos = fila.datos
        observaciones: list[cargas.ObservacionDetectada] = []
        vinculos: dict[str, Any] = {"fecha": contexto.fecha, "franja_id": contexto.franja_id}

        texto_dieta = datos.get("dieta_texto") or ""
        reconocida = dominio.reconocer_dietas(texto_dieta, contexto.diccionario)
        for desconocido in reconocida.desconocidos:
            sugerido = contexto.diccionario.get(desconocido.sugerencia or "")
            observaciones.append(
                cargas.ObservacionDetectada(
                    tipo="dieta_no_reconocida",
                    campo="dieta",
                    que_corregir=f"No se reconoce «{desconocido.texto}» como dieta del catálogo.",
                    valor_archivo=desconocido.texto,
                    sugerencia=sugerido.texto if sugerido else None,
                    guardar_equivalencia=True,
                )
            )
        if not reconocida.dietas and not reconocida.desconocidos:
            observaciones.append(
                cargas.ObservacionDetectada(
                    tipo="error", campo="dieta", que_corregir="La fila no trae dieta."
                )
            )
        if reconocida.dietas:
            costos, sin_servicio = servicio.datos_de_cobro(
                db, reconocida.dietas, contexto.franja_id, contexto.fecha
            )
            cobrada = dominio.dieta_que_se_cobra(reconocida.dietas, costos, sin_servicio)
            if cobrada is not None:
                vinculos["menu_dieta_id"] = cobrada
            if dominio.aviso_nada_via_oral(reconocida.dietas, sin_servicio):
                observaciones.append(
                    cargas.ObservacionDetectada(
                        tipo="aviso_nada_via_oral",
                        campo="dieta",
                        que_corregir="Nada vía oral viene con otra dieta: se cobra la otra.",
                        valor_archivo=texto_dieta,
                    )
                )

        observaciones.extend(self._cruzar_con_censo(contexto, datos, vinculos))
        return cargas.ResultadoFila(observaciones=observaciones, vinculos=vinculos)

    def _cruzar_con_censo(
        self, contexto: _ContextoLista, datos: Mapping[str, Any], vinculos: dict[str, Any]
    ) -> list[cargas.ObservacionDetectada]:
        cama = datos.get("cama") or ""
        if contexto.censo is None:
            return [
                cargas.ObservacionDetectada(
                    tipo="diferencia_censo",
                    campo="cama",
                    que_corregir="No hay un censo de esta área antes del corte; súbelo primero.",
                    valor_archivo=cama,
                )
            ]
        en_censo = contexto.censo.buscar(cama, datos.get("seccion_codigo") or "")
        if en_censo is None:
            return [
                cargas.ObservacionDetectada(
                    tipo="diferencia_censo",
                    campo="cama",
                    que_corregir=f"La cama {cama} no está en el censo que usa esta franja.",
                    valor_archivo=cama,
                )
            ]
        vinculos["seccion_id"] = en_censo.seccion_id
        vinculos["paciente_id"] = en_censo.paciente_id
        if en_censo.cama_id is not None:
            vinculos["cama_id"] = en_censo.cama_id
        nombre = datos.get("paciente") or ""
        if dominio.normalizar_texto(nombre) != dominio.normalizar_texto(en_censo.nombre):
            return [
                cargas.ObservacionDetectada(
                    tipo="diferencia_censo",
                    campo="paciente",
                    que_corregir=f"El nombre no coincide con el del censo para la cama {cama}.",
                    valor_archivo=nombre,
                    sugerencia=en_censo.nombre,
                )
            ]
        return []

    def aplicar(
        self,
        db: Session,
        carga: cargas.ContextoCarga,
        filas: Sequence[cargas.FilaParaAplicar],
    ) -> cargas.ResultadoAplicacion:
        return cargas.ResultadoAplicacion(filas_aplicadas=0)

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        filas = cargas.listar_filas_validas(db, carga_id, limite=5000)
        if not filas:
            return {}
        fecha = next((f.vinculos.get("fecha") for f in filas if f.vinculos.get("fecha")), None)
        franja_id = next(
            (f.vinculos.get("franja_id") for f in filas if f.vinculos.get("franja_id")), None
        )
        if fecha is None or franja_id is None:
            return {}
        corte = servicio.corte_de_franja(db, franja_id, fecha)
        censo = servicio.censo_de_referencia(db, self.area, corte)
        if censo is None:
            return {}
        secciones = {f.datos.get("seccion_codigo") for f in filas if f.datos.get("seccion_codigo")}
        camas_lista = {
            (f.datos.get("seccion_codigo") or "", f.datos.get("cama") or "")
            for f in filas
            if f.datos.get("cama")
        }
        faltantes = sum(
            1
            for candidatas in censo.camas.values()
            for cama in candidatas
            if cama.seccion_codigo in secciones
            and (cama.seccion_codigo, cama.cama) not in camas_lista
        )
        return {"camas_censo_faltantes": faltantes}

    def al_corregir_observacion(
        self, db: Session, observacion: cargas.ObservacionCorregida
    ) -> None:
        if observacion.tipo != "dieta_no_reconocida" or not observacion.valor_archivo:
            return
        dieta = servicio.dieta_de_correccion(db, observacion.correccion)
        if dieta is None:
            raise DatosInvalidos(
                {"correccion": "Elige una dieta del catálogo para guardar la equivalencia."}
            )
        servicio.guardar_equivalencia_desde_carga(
            db, observacion.valor_archivo, dieta, observacion.corregida_por
        )
        db.info.pop("_contexto_dinamica", None)


LECTORES_DINAMICA = (
    LectorDinamica("dinamica_hospitalizacion", "hospitalizacion"),
    LectorDinamica("dinamica_urgencias", "urgencias"),
)

for _lector_lista in LECTORES_DINAMICA:
    cargas.registrar_lector(_lector_lista)
