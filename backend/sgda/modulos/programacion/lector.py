from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
import xlrd

from sgda.core.errores import DatosInvalidos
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


def _leer_xls(ruta: Path) -> list[list[Any]]:
    libro = xlrd.open_workbook(str(ruta))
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


def _leer_xlsx(ruta: Path) -> list[list[Any]]:
    libro = openpyxl.load_workbook(str(ruta), read_only=True, data_only=True)
    try:
        hoja = libro.worksheets[0]
        return [list(fila) for fila in hoja.iter_rows(values_only=True)]
    finally:
        libro.close()


def _leer_csv(ruta: Path) -> list[list[Any]]:
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return [[c if c != "" else None for c in fila] for fila in csv.reader(archivo)]


def leer_tabla(ruta: Path) -> list[list[Any]]:
    with ruta.open("rb") as archivo:
        inicio = archivo.read(4)
    try:
        if inicio.startswith(_FIRMA_XLS):
            return _leer_xls(ruta)
        if inicio.startswith(_FIRMA_XLSX):
            return _leer_xlsx(ruta)
        return _leer_csv(ruta)
    except (xlrd.XLRDError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        raise _rechazo(
            f"No se pudo leer «{ruta.name}»: el archivo no es un Excel o está dañado."
        ) from error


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


def _ubicar_encabezado(tabla: list[list[Any]], nombre_archivo: str) -> tuple[int, dict[str, int]]:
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
            raise _rechazo(f"No se pudo leer «{nombre_archivo}»: falta la columna «{faltan[0]}».")
        return i, columnas
    raise _rechazo(
        f"No se pudo leer «{nombre_archivo}»: no se encontró la fila de columnas "
        "(CAMA, INGRESO, HISTORIA…)."
    )


def _generado_en(tabla: list[list[Any]], hasta: int, nombre_archivo: str) -> datetime:
    for fila in tabla[:hasta]:
        for valor in fila:
            fecha = _fecha_hora(valor)
            if fecha is not None and (isinstance(valor, datetime) or ":" in _texto(valor)):
                return fecha
    raise _rechazo(
        f"No se pudo leer «{nombre_archivo}»: el encabezado no trae la fecha y hora del censo."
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


def leer_censo(ruta: str | Path, nombre_archivo: str | None = None) -> CensoLeido:
    ruta = Path(ruta)
    nombre = nombre_archivo or ruta.name
    tabla = leer_tabla(ruta)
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
        raise _rechazo(f"No se pudo leer «{nombre}»: no trae ninguna sección.")
    return CensoLeido(generado_en=generado_en, secciones=secciones, total_declarado=total)


class LectorCenso:
    def __init__(self, tipo: str, area: str) -> None:
        self.tipo = tipo
        self.area = area

    def leer(self, ruta_archivo: str) -> list[dict[str, Any]]:
        return leer_censo(ruta_archivo).filas()

    def validar(self, db: Any, fila: dict[str, Any]) -> list[dict[str, str]]:
        return dominio.validar_fila_censo(fila)

    def aplicar(self, db: Any, fila_carga: Any) -> None:
        resultado = servicio.registrar_fila_censo(
            db, self.area, fila_carga.datos_originales, fila_carga.id
        )
        fila_carga.seccion_id = resultado["seccion_id"]
        fila_carga.paciente_id = resultado["paciente_id"]
        fila_carga.cama_id = resultado["cama_id"]
        fila_carga.fecha = resultado["fecha"]


LECTORES_CENSO = (
    LectorCenso("censo_hospitalizacion", "hospitalizacion"),
    LectorCenso("censo_urgencias", "urgencias"),
)
