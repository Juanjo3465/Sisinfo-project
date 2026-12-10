from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from types import SimpleNamespace
from typing import Any, BinaryIO

import openpyxl
import xlrd
from sqlalchemy.orm import Session

from sgda.core.errores import ErrorDominio
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cargas.servicio import (
    ArchivoIlegible,
    ContextoCarga,
    FilaLeida,
    FilaParaAplicar,
    Lectura,
    ObservacionDetectada,
    ResultadoAplicacion,
    ResultadoFila,
)
from sgda.modulos.consumos_medicos import servicio as consumos
from sgda.modulos.convenios import servicio as convenios
from sgda.modulos.envios import servicio as envios
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import servicio as programacion

SUBTIPOS = ("pc01", "pc02", "pc03")
PERMISO_HOTELERIA = "cargas.contingencia_hoteleria"
PERMISO_ENVIOS = "cargas.contingencia_envios"

COLUMNAS: dict[str, tuple[str, ...]] = {
    "historia_clinica": (
        "historia clinica",
        "historia",
        "hc",
        "no historia",
        "numero historia",
        "numero de historia",
    ),
    "cama": ("cama", "no cama", "numero cama"),
    "seccion": ("seccion", "codigo seccion", "codigo de seccion"),
    "dieta": ("dieta", "codigo dieta", "nombre dieta", "codigo de dieta"),
    "observaciones": ("observaciones", "observacion"),
    "fecha": ("fecha", "fecha servicio", "fecha de servicio"),
    "franja": ("franja", "comida"),
    "hora": ("hora de envio", "hora envio", "hora de entrega", "hora entrega", "hora"),
    "producto": ("producto", "adicional"),
    "documento": (
        "documento",
        "cedula",
        "documento medico",
        "numero documento",
        "numero de documento",
    ),
    "nombre": ("nombre", "nombre medico", "medico", "nombre del medico"),
    "menu": ("menu", "menu medico"),
}
REQUERIDAS: dict[str, tuple[str, ...]] = {
    "pc01": ("historia_clinica", "dieta"),
    "pc02": ("seccion", "hora"),
    "pc03": ("documento",),
}
ETIQUETAS = {
    "historia_clinica": "Historia clínica",
    "dieta": "Dieta",
    "seccion": "Sección",
    "hora": "Hora de envío",
    "documento": "Documento",
}
NOMBRES_FORMATO = {"pc01": "PC-01", "pc02": "PC-02", "pc03": "PC-03"}
# A quién sirve la franja de cada formato: pacientes (dietas y envíos) o médicos (comidas).
# El contrato puede tener una franja de pacientes y otra de médicos con el mismo nombre
# («Almuerzo»): la columna «Franja» se resuelve primero entre las del tipo del formato.
APLICA_A_POR_SUBTIPO = {
    "pc01": ("pacientes", "ambos"),
    "pc02": ("pacientes", "ambos"),
    "pc03": ("medicos", "ambos"),
}
OBSERVACIONES_QUE_DEJAN_FUERA = frozenset(
    {"fuera_del_periodo", "seccion_ya_enviada", "ya_registrado"}
)
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_FILAS_ENCABEZADO = 20
_FIRMA_XLSX = b"PK"
_FIRMA_XLS = b"\xd0\xcf\x11\xe0"


def normalizar(texto: Any) -> str:
    plano = unicodedata.normalize("NFKD", str(texto or ""))
    plano = "".join(c for c in plano if not unicodedata.combining(c)).lower()
    plano = re.sub(r"[^a-z0-9]+", " ", plano.replace("º", " ").replace("°", " "))
    return " ".join(plano.split())


_ALIAS = {normalizar(alias): clave for clave, alias_ in COLUMNAS.items() for alias in alias_}


def _texto_celda(valor: Any) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        # Una celda de solo hora llega con la fecha base de Excel (1899-12-30/31, o 1900):
        # se mira antes que «medianoche = fecha» para que 00:00 siga siendo una hora.
        if valor.year < 1901:
            return valor.strftime("%H:%M")
        if valor.time() == time(0, 0):
            return valor.date().isoformat()
        return valor.strftime("%Y-%m-%dT%H:%M")
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, time):
        return valor.strftime("%H:%M")
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    texto = " ".join(str(valor).split())
    return texto or None


def _matriz_xlsx(contenido: bytes) -> list[list[Any]]:
    libro = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    try:
        hoja = libro.worksheets[0]
        return [list(fila) for fila in hoja.iter_rows(values_only=True)]
    finally:
        libro.close()


def _matriz_xls(contenido: bytes) -> list[list[Any]]:
    libro = xlrd.open_workbook(file_contents=contenido)
    hoja = libro.sheet_by_index(0)
    matriz = []
    for i in range(hoja.nrows):
        fila = []
        for j in range(hoja.ncols):
            celda = hoja.cell(i, j)
            if celda.ctype == xlrd.XL_CELL_DATE:
                fila.append(xlrd.xldate_as_datetime(celda.value, libro.datemode))
            else:
                fila.append(celda.value)
        matriz.append(fila)
    return matriz


def _matriz_csv(contenido: bytes) -> list[list[Any]]:
    # Excel en español guarda el CSV en cp1252: si no es UTF-8 válido se lee así, como los
    # lectores de P3 y P7 (sin esto, «Historia clínica» o «Sección» no se reconocen).
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = contenido.decode("cp1252", errors="replace")
    muestra = texto[:4096]
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    return [list(fila) for fila in csv.reader(io.StringIO(texto), dialecto)]


def matriz_desde_bytes(contenido: bytes, tipo_archivo: str) -> list[list[Any]]:
    if tipo_archivo == "csv":
        return _matriz_csv(contenido)
    if contenido.startswith(_FIRMA_XLS):
        return _matriz_xls(contenido)
    if contenido.startswith(_FIRMA_XLSX):
        return _matriz_xlsx(contenido)
    raise ArchivoIlegible("El archivo no es un Excel ni un CSV que podamos leer.")


def _encabezados(matriz: list[list[Any]]) -> tuple[int, dict[int, str]]:
    for indice, fila in enumerate(matriz[:_FILAS_ENCABEZADO]):
        mapa: dict[int, str] = {}
        for posicion, celda in enumerate(fila):
            clave = _ALIAS.get(normalizar(celda))
            if clave is not None and clave not in mapa.values():
                mapa[posicion] = clave
        if len(mapa) >= 2:
            return indice, mapa
    raise ArchivoIlegible(
        "No encontramos los encabezados del formato de contingencia, por ejemplo "
        "«Historia clínica» y «Dieta» (PC-01), «Sección» y «Hora de envío» (PC-02) "
        "o «Documento» y «Fecha» (PC-03)."
    )


def filas_desde_matriz(matriz: list[list[Any]]) -> list[FilaLeida]:
    indice, mapa = _encabezados(matriz)
    filas = []
    for numero, fila in enumerate(matriz[indice + 1 :], start=indice + 2):
        datos = dict.fromkeys(mapa.values())
        for posicion, clave in mapa.items():
            if posicion < len(fila):
                datos[clave] = _texto_celda(fila[posicion])
        if any(valor for valor in datos.values()):
            filas.append(FilaLeida(numero_fila=numero, datos=datos))
    return filas


def fecha_de_texto(texto: str | None) -> date | None:
    if not texto:
        return None
    limpio = texto.strip()
    for formato in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(limpio, formato).date()
        except ValueError:
            continue
    return None


def hora_de_texto(texto: str | None) -> time | None:
    if not texto:
        return None
    limpio = normalizar(texto)
    sufijo = re.search(r"\b([ap]) ?m\b", limpio)
    if sufijo is not None:
        limpio = limpio[: sufijo.start()].strip()
    else:
        # «12:00 m.» (meridiano) y «14:00 h» / «14:00 hrs»: el sufijo no cambia la hora.
        limpio = re.sub(r" (m|h|hs|hrs|horas)$", "", limpio)
    partes = re.search(r"(\d{1,2}) (\d{2})(?: \d{2})?$", limpio) or re.fullmatch(
        r"(\d{1,2})(\d{2})", limpio
    )
    if partes is None:
        return None
    horas, minutos = int(partes.group(1)), int(partes.group(2))
    if sufijo is not None:
        if not 1 <= horas <= 12:
            return None
        horas = horas % 12 + (12 if sufijo.group(1) == "p" else 0)
    if horas > 23 or minutos > 59:
        return None
    return time(horas, minutos)


def fecha_corta(dia: date | None) -> str:
    if dia is None:
        return "otra fecha"
    return f"{dia.day} {_MESES[dia.month - 1]}"


def _error(campo: str, mensaje: str, valor: Any = None) -> ObservacionDetectada:
    return ObservacionDetectada(
        tipo="error",
        campo=campo,
        que_corregir=mensaje,
        valor_archivo=None if valor is None else str(valor),
    )


def _fuera(campo: str, mensaje: str, valor: Any = None) -> ObservacionDetectada:
    return ObservacionDetectada(
        tipo="fuera_del_periodo",
        campo=campo,
        que_corregir=mensaje,
        valor_archivo=None if valor is None else str(valor),
    )


@dataclass
class Revision:
    observaciones: list[ObservacionDetectada]
    vinculos: dict[str, Any]
    extra: dict[str, Any]

    @property
    def aplicable(self) -> bool:
        return not any(o.bloquea for o in self.observaciones)

    @property
    def queda_fuera(self) -> bool:
        return any(o.tipo in OBSERVACIONES_QUE_DEJAN_FUERA for o in self.observaciones)


def _autor_de_carga(usuario_id: int) -> SimpleNamespace:
    """Quien subió la carga, para la bitácora del módulo dueño: solo su `id`, igual que la
    contingencia de envíos de P5. No se inventan rol ni permisos: la aplicación corre en el
    trabajador, sin sesión, y el permiso ya se revisó al subir la carga."""
    return SimpleNamespace(id=usuario_id)


class LectorContingencia:
    tipo = "contingencia"
    subtipos = SUBTIPOS
    campos_requeridos = ("fecha_servicio", "franja_id", "motivo")

    def permiso_cargar(self, subtipo: str | None) -> str:
        return PERMISO_ENVIOS if subtipo == "pc02" else PERMISO_HOTELERIA

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        errores: dict[str, str] = {}
        if not str(campos.get("motivo") or "").strip():
            errores["motivo"] = "Escribe el motivo de la contingencia."
        fecha = campos.get("fecha_servicio")
        franja_id = campos.get("franja_id")
        if fecha is not None and franja_id is not None:
            normales = [
                f for f in parametros.obtener_franjas_del_dia(db, fecha) if f["tipo"] == "normal"
            ]
            if all(f["id"] != franja_id for f in normales):
                errores["franja_id"] = "Esa franja no existe o no está activa en esa fecha."
        return errores

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> Lectura:
        matriz = matriz_desde_bytes(flujo.read(), tipo_archivo)
        if not matriz:
            raise ArchivoIlegible("El archivo está vacío.")
        return Lectura(filas=filas_desde_matriz(matriz))

    def validar(self, db: Session, carga: ContextoCarga, fila: FilaLeida) -> ResultadoFila:
        revision = self.revisar(db, carga, fila.datos, fila.numero_fila)
        return ResultadoFila(
            observaciones=revision.observaciones,
            vinculos=revision.vinculos,
            resultado="nuevo",
        )

    def revisar(
        self, db: Session, carga: ContextoCarga, datos: Mapping[str, Any], numero_fila: int
    ) -> Revision:
        subtipo = carga.subtipo or ""
        faltantes = [c for c in REQUERIDAS.get(subtipo, ()) if c not in datos]
        if faltantes:
            etiqueta = ETIQUETAS.get(faltantes[0], faltantes[0])
            formato = NOMBRES_FORMATO.get(subtipo, subtipo)
            return Revision(
                [_error(faltantes[0], f"Falta la columna «{etiqueta}» del formato {formato}.")],
                {},
                {},
            )
        observaciones: list[ObservacionDetectada] = []
        vinculos: dict[str, Any] = {}
        fecha = carga.fecha_servicio
        if datos.get("fecha"):
            fecha = fecha_de_texto(datos["fecha"])
            if fecha is None:
                observaciones.append(
                    _error(
                        "fecha", "Escribe la fecha como AAAA-MM-DD o DD/MM/AAAA.", datos["fecha"]
                    )
                )
        if fecha is None:
            return Revision(observaciones or [_error("fecha", "Falta la fecha.")], vinculos, {})
        vinculos["fecha"] = fecha
        franja = self._franja(
            db, fecha, datos.get("franja"), carga.franja_id, observaciones, subtipo
        )
        if franja is not None:
            vinculos["franja_id"] = franja["id"]
        fuera = self._periodo(db, carga, fecha)
        if fuera:
            # La fila queda fuera del periodo y no se puede corregir para que entre [API 12.1]:
            # se acepta con nota. Validar el resto (médico, menú, convenio…) solo sumaría
            # errores bloqueantes que impedirían aplicar las demás filas de la carga.
            return Revision(fuera, vinculos, {})
        if franja is None:
            return Revision(observaciones, vinculos, {})
        extra: dict[str, Any] = {}
        if subtipo == "pc01":
            self._revisar_dieta(db, fecha, franja, datos, observaciones, vinculos, extra)
        elif subtipo == "pc02":
            self._revisar_envio(db, fecha, franja, datos, observaciones, vinculos, extra)
        elif subtipo == "pc03":
            self._revisar_comida(
                db, carga, numero_fila, fecha, franja, datos, observaciones, vinculos
            )
        return Revision(observaciones, vinculos, extra)

    def _franja(
        self,
        db: Session,
        fecha: date,
        texto: str | None,
        franja_formulario: int | None,
        observaciones: list[ObservacionDetectada],
        subtipo: str = "",
    ) -> dict | None:
        normales = [
            f for f in parametros.obtener_franjas_del_dia(db, fecha) if f["tipo"] == "normal"
        ]
        if texto:
            buscado = normalizar(texto)
            candidatas = [f for f in normales if buscado in (normalizar(f["nombre"]), str(f["id"]))]
            if candidatas:
                tipos = APLICA_A_POR_SUBTIPO.get(subtipo, ())
                del_tipo = [f for f in candidatas if f.get("aplica_a") in tipos]
                # Si solo hay una del otro tipo, se devuelve igual: la revisión del formato
                # dirá «Esa franja no es de médicos/pacientes», que es más claro.
                return (del_tipo or candidatas)[0]
            observaciones.append(_error("franja", "Esa franja no existe en esa fecha.", texto))
            return None
        for franja in normales:
            if franja["id"] == franja_formulario:
                return franja
        observaciones.append(_error("franja", "La franja no existe en esa fecha."))
        return None

    def _periodo(
        self, db: Session, carga: ContextoCarga, fecha: date
    ) -> list[ObservacionDetectada]:
        periodo = parametros.periodo_de_fecha(db, fecha)
        valor = fecha.isoformat()
        if periodo is None:
            return [_fuera("fecha", "No hay un periodo que cubra esa fecha.", valor)]
        if periodo.estado in ("aprobado", "cerrando"):
            estado = "aprobado" if periodo.estado == "aprobado" else "cerrándose"
            return [_fuera("fecha", f"El periodo de esa fecha ya está {estado}.", valor)]
        if carga.periodo_id is not None and periodo.id != carga.periodo_id:
            mensaje = (
                f"Sube por separado lo del {fecha_corta(carga.fecha_servicio)} "
                f"y lo del {fecha_corta(fecha)}."
            )
            return [_fuera("fecha", mensaje, valor)]
        return []

    def _revisar_dieta(
        self,
        db: Session,
        fecha: date,
        franja: dict,
        datos: Mapping[str, Any],
        observaciones: list[ObservacionDetectada],
        vinculos: dict[str, Any],
        extra: dict[str, Any],
    ) -> None:
        if franja.get("aplica_a") not in ("pacientes", "ambos"):
            observaciones.append(
                _error("franja", "Esa franja no es de pacientes.", franja["nombre"])
            )
            return
        historia = datos.get("historia_clinica")
        paciente_id = programacion.paciente_por_historia(db, historia) if historia else None
        if paciente_id is None:
            observaciones.append(
                _error(
                    "historia_clinica",
                    "No hay un paciente con esa historia clínica en los censos.",
                    historia,
                )
            )
        else:
            vinculos["paciente_id"] = paciente_id
        seccion_id = None
        if datos.get("seccion"):
            seccion_id = programacion.seccion_por_codigo(db, datos["seccion"])
            if seccion_id is None:
                observaciones.append(_error("seccion", "Esa sección no existe.", datos["seccion"]))
        if seccion_id is not None and datos.get("cama"):
            cama_id = programacion.cama_de_seccion(db, seccion_id, datos["cama"])
            if cama_id is None:
                observaciones.append(
                    _error("cama", "Esa cama no existe en la sección.", datos["cama"])
                )
            else:
                vinculos["cama_id"] = cama_id
        extra["seccion_archivo_id"] = seccion_id
        texto_dieta = datos.get("dieta")
        menu_id = programacion.dieta_de_correccion(db, texto_dieta) if texto_dieta else None
        if menu_id is None:
            observaciones.append(
                _error(
                    "dieta",
                    "No reconocemos esa dieta: escribe su código o su nombre del catálogo.",
                    texto_dieta,
                )
            )
        else:
            vinculos["menu_dieta_id"] = menu_id
        if paciente_id is None:
            return
        seccion_final = programacion.seccion_para_contingencia(db, paciente_id, seccion_id)
        if seccion_final is None:
            observaciones.append(
                _error("seccion", "El paciente no tiene ubicación: escribe su sección.", historia)
            )
            return
        vinculos["seccion_id"] = seccion_final
        if envios.envio_registrado(
            db, fecha=fecha, franja_id=franja["id"], seccion_id=seccion_final, paciente_id=None
        ):
            observaciones.append(
                ObservacionDetectada(
                    tipo="seccion_ya_enviada",
                    campo="seccion",
                    que_corregir="La cocina ya envió esa sección en esa fecha y franja.",
                    valor_archivo=datos.get("seccion"),
                )
            )

    def _revisar_envio(
        self,
        db: Session,
        fecha: date,
        franja: dict,
        datos: Mapping[str, Any],
        observaciones: list[ObservacionDetectada],
        vinculos: dict[str, Any],
        extra: dict[str, Any],
    ) -> None:
        seccion_id = programacion.seccion_por_codigo(db, datos.get("seccion") or "")
        if seccion_id is None:
            observaciones.append(_error("seccion", "Esa sección no existe.", datos.get("seccion")))
        else:
            vinculos["seccion_id"] = seccion_id
        hora = hora_de_texto(datos.get("hora"))
        if hora is None:
            observaciones.append(
                _error("hora", "Escribe la hora de envío como HH:MM.", datos.get("hora"))
            )
        else:
            extra["hora"] = hora
        paciente_id = None
        if datos.get("historia_clinica"):
            paciente_id = programacion.paciente_por_historia(db, datos["historia_clinica"])
            if paciente_id is None:
                observaciones.append(
                    _error(
                        "historia_clinica",
                        "No hay un paciente con esa historia clínica en los censos.",
                        datos["historia_clinica"],
                    )
                )
            else:
                vinculos["paciente_id"] = paciente_id
        if seccion_id is not None and envios.envio_registrado(
            db, fecha=fecha, franja_id=franja["id"], seccion_id=seccion_id, paciente_id=paciente_id
        ):
            observaciones.append(
                ObservacionDetectada(
                    tipo="ya_registrado",
                    campo="seccion",
                    que_corregir="Ese envío ya está registrado en el sistema.",
                    valor_archivo=datos.get("seccion"),
                )
            )

    def _revisar_comida(
        self,
        db: Session,
        carga: ContextoCarga,
        numero_fila: int,
        fecha: date,
        franja: dict,
        datos: Mapping[str, Any],
        observaciones: list[ObservacionDetectada],
        vinculos: dict[str, Any],
    ) -> None:
        if franja.get("aplica_a") not in ("medicos", "ambos"):
            observaciones.append(_error("franja", "Esa franja no es de médicos.", franja["nombre"]))
            return
        documento = datos.get("documento")
        medico = convenios.buscar_medico_por_documento(db, documento) if documento else None
        if medico is None:
            observaciones.append(
                _error("documento", "No hay un médico con ese documento.", documento)
            )
        else:
            vinculos["medico_id"] = int(medico["id"])
        menus = [
            m
            for m in parametros.obtener_menus_medicos_franja(db, franja["id"], fecha)
            if not m.get("sin_servicio")
        ]
        if datos.get("menu"):
            buscado = normalizar(datos["menu"])
            elegido = next(
                (
                    m
                    for m in menus
                    if buscado in (normalizar(m["nombre"]), normalizar(m.get("codigo")))
                ),
                None,
            )
            if elegido is None:
                observaciones.append(
                    _error("menu", "Ese menú no existe para esa franja.", datos["menu"])
                )
            else:
                vinculos["menu_dieta_id"] = elegido["id"]
        if medico is None:
            return
        medico_id = int(medico["id"])
        if not datos.get("menu"):
            convenio = convenios.obtener_convenio_mes(db, medico_id, fecha.replace(day=1))
            if convenio is None or convenio.get("estado") != "vigente":
                observaciones.append(
                    _error("menu", "El médico no tiene convenio vigente ese mes: escribe el menú.")
                )
            elif not menus:
                observaciones.append(
                    _error("menu", "Esa franja no tiene menús de médicos: escribe el menú.")
                )
        existentes = consumos.comidas_del_periodo_para_cruce(db, fecha, fecha)["comidas"]
        repetida_en_sistema = any(
            c["medico_id"] == medico_id and c["franja_id"] == franja["id"] and not c["anulada"]
            for c in existentes
        )
        repetida_en_archivo = next(
            (
                f.numero_fila
                for f in cargas.filas_de_carga_por_medico_fecha(
                    db, carga.carga_id, medico_id, fecha, excluir_numero_fila=numero_fila
                )
                # Solo una fila ANTERIOR es «la otra copia»: si no, al aplicar cada fila del
                # par vería a la otra y ninguna entraría.
                if f.vinculos.get("franja_id") == franja["id"] and f.numero_fila < numero_fila
            ),
            None,
        )
        if repetida_en_sistema or repetida_en_archivo is not None:
            mensaje = (
                "Esa comida ya está registrada en el sistema."
                if repetida_en_sistema
                else f"Esa comida está repetida en el archivo (fila {repetida_en_archivo})."
            )
            observaciones.append(
                ObservacionDetectada(
                    tipo="ya_registrado",
                    campo="documento",
                    que_corregir=mensaje,
                    valor_archivo=documento,
                )
            )

    def aplicar(
        self, db: Session, carga: ContextoCarga, filas: Sequence[FilaParaAplicar]
    ) -> ResultadoAplicacion:
        aplicadas = 0
        omitidas = 0
        # Solo conteos por motivo (código de error del módulo dueño), nunca datos de la fila
        # [LT 11.5]: así quien aplica sabe por qué una fila no entró (p. ej. el periodo se
        # aprobó entre la validación y la aplicación) sin que el error se pierda.
        motivos: dict[str, int] = {}
        for fila in filas:
            datos = {**fila.datos, **fila.correcciones}
            motivo = None
            try:
                with db.begin_nested():
                    hecha = self._aplicar_fila(db, carga, fila, datos)
            except ErrorDominio as error:
                hecha, motivo = False, str(error.codigo)
            if hecha:
                aplicadas += 1
            else:
                omitidas += 1
                clave = f"omitidas_{motivo or 'con_observacion'}"
                motivos[clave] = motivos.get(clave, 0) + 1
        return ResultadoAplicacion(
            filas_aplicadas=aplicadas,
            filas_omitidas=omitidas,
            detalle={carga.subtipo or "contingencia": aplicadas, **motivos},
        )

    def _aplicar_fila(
        self,
        db: Session,
        carga: ContextoCarga,
        fila: FilaParaAplicar,
        datos: Mapping[str, Any],
    ) -> bool:
        revision = self.revisar(db, carga, datos, fila.numero_fila)
        if not revision.aplicable or revision.queda_fuera:
            return False
        v = revision.vinculos
        if carga.subtipo == "pc01":
            programacion.crear_dieta_contingencia(
                db,
                fecha=v["fecha"],
                franja_id=v["franja_id"],
                paciente_id=v["paciente_id"],
                menu_dieta_id=v["menu_dieta_id"],
                usuario_id=carga.cargada_por,
                observaciones=datos.get("observaciones"),
                seccion_id=revision.extra.get("seccion_archivo_id"),
                cama_id=v.get("cama_id"),
                fila_carga_id=fila.id,
            )
            return True
        if carga.subtipo == "pc02":
            enviado_en = (
                datetime.combine(v["fecha"], revision.extra["hora"], tzinfo=ZONA_LOCAL)
                .astimezone(UTC)
                .replace(tzinfo=None)
            )
            envios.crear_envio_contingencia(
                db,
                fecha=v["fecha"],
                franja_id=v["franja_id"],
                seccion_id=v["seccion_id"],
                paciente_id=v.get("paciente_id"),
                enviado_en=enviado_en,
                usuario_id=carga.cargada_por,
                fila_carga_id=fila.id,
            )
            return True
        if carga.subtipo == "pc03":
            consumos.crear_comida_contingencia(
                db,
                usuario=_autor_de_carga(carga.cargada_por),
                medico_id=v["medico_id"],
                fecha=v["fecha"],
                franja_id=v["franja_id"],
                fila_carga_id=fila.id,
                menu_dieta_id=v.get("menu_dieta_id"),
            )
            return True
        return False

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        return {}


LECTOR = LectorContingencia()
cargas.registrar_lector(LECTOR)
