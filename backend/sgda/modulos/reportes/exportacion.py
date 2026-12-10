"""Servicio común de exportación (`…/exportar`) [API 1.8], [LT 11.4], [guía P11 T1].

Un endpoint `…/exportar` de cualquier lista o reporte hace tres cosas: valida su
permiso y sus filtros (igual que su `GET`), llama a `exportar_o_encolar` con el
nombre de su **fuente** y devuelve `respuesta_http(resultado)`. El resto es de aquí:

- **Fuentes registradas.** Cada lista registra una `FuenteExportacion` (`contar` y
  `generar`) con `registrar_fuente`. El mismo `generar` sirve al camino síncrono y al
  trabajo `exportar_archivo`, así el archivo es igual por los dos caminos.
- **200 o 202 (D4).** Hasta `UMBRAL_EXPORTACION_SYNC` filas: 200 con el archivo
  (`Content-Disposition: attachment`). Por encima: 202 con un trabajo que guarda el
  archivo en `archivos` por 7 días, con `subido_por` = quien lo pidió (si no, su
  `GET /archivos/{id}` daría 403). El PDF siempre es síncrono: `archivos` solo guarda
  xls, xlsx y csv, así que un PDF de más filas que el umbral responde 400.
- **Formatos.** Por la API solo `xlsx` y `pdf` (`FormatoExportacion`, D4). `csv`
  existe para uso interno y no se expone en `formato`.
- **Anti-inyección [LT 11.4].** XLSX y CSV se arman solo con `core.exportacion`
  (`libro_desde_filas`, `csv_desde_filas`); la única fórmula es la fila de totales que
  calcula el sistema (`escribir_formula`). En PDF, todo texto se escapa antes de ir a
  un `Paragraph` de reportlab (que interpreta marcas como `<link>` o `<font>`).
- **Bitácora [API 1.11].** Toda exportación, 200 o 202, deja una fila
  `accion = "exportar"` con fuente, formato, filas, modo y filtros. Los filtros de
  texto libre (`q`, nombres, documentos) se guardan como `[omitido]`: no se sabe si
  alguien buscó a un paciente por su nombre (Ley 1581).

Los filtros se normalizan a JSON antes de llegar a la fuente, en los dos caminos:
la fuente siempre recibe fechas como texto ISO y números como en JSON.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import quote
from xml.sax.saxutils import escape

from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from sgda.core import trabajos
from sgda.core.db import caso_de_uso
from sgda.core.errores import DatosInvalidos
from sgda.core.exportacion import (
    csv_desde_filas,
    escribir_formula,
    escribir_texto,
    libro_desde_filas,
)
from sgda.core.seguridad import UsuarioActual
from sgda.core.tiempo import a_local, ahora_utc
from sgda.modulos.auditoria import servicio as auditoria

# --- Parámetros con nombre (D4) -------------------------------------------------

# Filas máximas de una exportación síncrona (200) [API 1.8]. Las pruebas lo bajan.
UMBRAL_EXPORTACION_SYNC = 5000

TIPO_TRABAJO = "exportar_archivo"

FormatoExportacion = Literal["xlsx", "pdf"]
"""Formatos que acepta `…/exportar?formato=` (D4). Úsalo como tipo del query param."""

FORMATOS_PUBLICOS: tuple[str, ...] = ("xlsx", "pdf")
FORMATOS: tuple[str, ...] = ("xlsx", "pdf", "csv")  # csv: solo uso interno

TIPOS_MIME = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "csv": "text/csv; charset=utf-8",
}

# Filtros de texto libre que nunca se copian a la bitácora ni al trabajo tal cual.
FILTROS_TEXTO_LIBRE = frozenset({"q", "nombre", "documento", "historia_clinica", "paciente"})
OMITIDO = "[omitido]"

ETIQUETA_TOTAL = "Total"


# --- Tipos ----------------------------------------------------------------------


@dataclass(frozen=True)
class Solicitante:
    """Quién pidió la exportación. Viaja en el trabajo para que el trabajador genere el
    archivo con el mismo permiso y alcance (por ejemplo, sin textos clínicos para
    Hotelería). Sin nombre ni usuario: no viajan datos personales en el trabajo."""

    id: int
    rol: str
    rol_base: str | None = None
    permisos: frozenset[str] = frozenset()
    es_lider: bool = False

    @classmethod
    def de_usuario(cls, usuario: UsuarioActual) -> Solicitante:
        return cls(
            usuario.id,
            usuario.rol,
            usuario.rol_base,
            frozenset(usuario.permisos),
            bool(usuario.es_lider),
        )

    def a_json(self) -> dict:
        return {
            "id": self.id,
            "rol": self.rol,
            "rol_base": self.rol_base,
            "permisos": sorted(self.permisos),
            "es_lider": self.es_lider,
        }

    @classmethod
    def desde_json(cls, datos: Mapping[str, Any]) -> Solicitante:
        return cls(
            int(datos["id"]),
            str(datos["rol"]),
            datos.get("rol_base"),
            frozenset(datos.get("permisos") or ()),
            bool(datos.get("es_lider", False)),
        )

    def como_usuario(self) -> UsuarioActual:
        """Un `UsuarioActual` para llamar al servicio del dueño de una lista con el
        mismo permiso y alcance (en el trabajador no hay sesión: `sesion_id = 0`)."""
        return UsuarioActual(
            id=self.id,
            usuario="",
            nombre="",
            rol=self.rol,
            rol_base=self.rol_base,
            es_lider=self.es_lider,
            permisos=self.permisos,
            sesion_id=0,
        )


@dataclass(frozen=True)
class Tabla:
    """Lo que genera una fuente: título, columnas y filas en tipos nativos (texto,
    `int`, `Decimal`, `date`, `bool`, `None`).

    `columnas_total`: índices (desde 0) de columnas numéricas que llevan fila de total
    al final. En XLSX el total es una fórmula `SUM` del sistema; en CSV y PDF se suma
    en `Decimal`. `nota`: una línea bajo el título del PDF (p. ej. el rango)."""

    titulo: str
    columnas: tuple[str, ...]
    filas: Sequence[Sequence[Any]]
    columnas_total: tuple[int, ...] = ()
    nota: str | None = None


Contador = Callable[[Session, Solicitante, dict], int]
Generador = Callable[[Session, Solicitante, dict], Tabla]


@dataclass(frozen=True)
class FuenteExportacion:
    """Una lista o reporte exportable. `contar` debe ser barato (`COUNT`); `generar`
    devuelve la `Tabla`. Ninguna de las dos comprueba permisos: lo hizo el endpoint."""

    nombre: str
    nombre_archivo: str  # base del nombre descargado, p. ej. "reporte-desempeno"
    contar: Contador
    generar: Generador


@dataclass(frozen=True)
class ArchivoExportado:
    nombre: str
    tipo_mime: str
    contenido: bytes
    filas: int


# --- Registro de fuentes --------------------------------------------------------

_fuentes: dict[str, FuenteExportacion] = {}


def registrar_fuente(fuente: FuenteExportacion) -> None:
    """Registra una fuente exportable. Registrar dos veces el mismo nombre es un error
    de programación."""
    if fuente.nombre in _fuentes:
        raise ValueError(f"Ya hay una fuente de exportación llamada {fuente.nombre!r}")
    _fuentes[fuente.nombre] = fuente


def obtener_fuente(nombre: str) -> FuenteExportacion:
    try:
        return _fuentes[nombre]
    except KeyError:
        raise ValueError(f"Fuente de exportación desconocida: {nombre!r}") from None


# --- Caso de uso ----------------------------------------------------------------


@caso_de_uso
def exportar_o_encolar(
    db: Session,
    usuario: UsuarioActual,
    *,
    fuente: str,
    formato: str,
    filtros: Mapping[str, Any] | None = None,
) -> ArchivoExportado | dict:
    """Exporta en el momento (devuelve `ArchivoExportado`) o encola el trabajo
    `exportar_archivo` (devuelve el cuerpo del 202). En los dos casos escribe la
    bitácora en la misma transacción. El endpoint ya validó permiso y filtros."""
    if formato not in FORMATOS:
        raise DatosInvalidos({"formato": "Formato no permitido. Usa xlsx o pdf."})
    origen = obtener_fuente(fuente)
    solicitante = Solicitante.de_usuario(usuario)
    filtros_json = filtros_a_json(filtros or {})
    total = origen.contar(db, solicitante, filtros_json)

    if total <= UMBRAL_EXPORTACION_SYNC:
        archivo = generar_archivo(db, solicitante, origen, formato, filtros_json)
        _bitacora(db, usuario, origen, formato, filtros_json, archivo.filas, "directa")
        return archivo

    if formato == "pdf":
        raise DatosInvalidos(
            {
                "formato": (
                    f"El PDF admite hasta {UMBRAL_EXPORTACION_SYNC:,} filas".replace(",", ".")
                    + ". Para más, exporta en Excel (xlsx)."
                )
            }
        )
    trabajo = trabajos.encolar(
        db,
        TIPO_TRABAJO,
        datos={
            "fuente": origen.nombre,
            "formato": formato,
            "filtros": filtros_json,
            "usuario_solicitante_id": usuario.id,
            "solicitante": solicitante.a_json(),
        },
        creado_por=usuario.id,
    )
    _bitacora(db, usuario, origen, formato, filtros_json, total, "trabajo", trabajo_id=trabajo.id)
    return trabajos.respuesta_aceptada(trabajo)


def generar_archivo(
    db: Session,
    solicitante: Solicitante,
    origen: FuenteExportacion,
    formato: str,
    filtros_json: dict,
    ahora: datetime | None = None,
) -> ArchivoExportado:
    """Genera el archivo de una fuente (lo usan el camino síncrono y el trabajo)."""
    tabla = origen.generar(db, solicitante, filtros_json)
    contenido = renderizar(tabla, formato)
    momento = a_local(ahora or ahora_utc())
    nombre = f"{_nombre_seguro(origen.nombre_archivo)}-{momento:%Y%m%d-%H%M}.{formato}"
    return ArchivoExportado(nombre, TIPOS_MIME[formato], contenido, len(tabla.filas))


def _bitacora(
    db: Session,
    usuario: UsuarioActual,
    origen: FuenteExportacion,
    formato: str,
    filtros_json: dict,
    filas: int,
    modo: str,
    trabajo_id: int | None = None,
) -> None:
    auditoria.registrar(
        db,
        usuario,
        auditoria.Acciones.EXPORTAR,
        tabla="trabajo" if trabajo_id is not None else None,
        registro_id=trabajo_id,
        despues={
            "fuente": origen.nombre,
            "formato": formato,
            "filas": filas,
            "modo": modo,
            "filtros": filtros_para_bitacora(filtros_json),
        },
    )


# --- Filtros --------------------------------------------------------------------


def _json_por_defecto(valor: Any) -> Any:
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, date):  # cubre datetime
        return valor.isoformat()
    if isinstance(valor, set | frozenset | tuple):
        return sorted(valor) if isinstance(valor, set | frozenset) else list(valor)
    raise TypeError(f"Filtro no serializable: {type(valor).__name__}")


def filtros_a_json(filtros: Mapping[str, Any]) -> dict:
    """Filtros listos para JSON (fechas ISO, `Decimal` como texto). Los `None` se
    quitan: un filtro vacío es lo mismo que no filtrar."""
    limpios = {k: v for k, v in filtros.items() if v is not None}
    return json.loads(json.dumps(limpios, default=_json_por_defecto, sort_keys=True))


def filtros_para_bitacora(filtros_json: Mapping[str, Any]) -> dict:
    """Filtros sin texto libre: se sabe que se usó `q`, no qué se buscó."""
    return {k: (OMITIDO if k in FILTROS_TEXTO_LIBRE else v) for k, v in filtros_json.items()}


# --- Render ---------------------------------------------------------------------


def renderizar(tabla: Tabla, formato: str) -> bytes:
    if formato == "xlsx":
        return _xlsx(tabla)
    if formato == "csv":
        return _csv(tabla)
    if formato == "pdf":
        return _pdf(tabla)
    raise ValueError(f"Formato desconocido: {formato!r}")


def _validar_totales(tabla: Tabla) -> None:
    for indice in tabla.columnas_total:
        if not 0 <= indice < len(tabla.columnas):
            raise ValueError(f"columnas_total fuera de rango: {indice}")


def _sumas(tabla: Tabla) -> dict[int, Decimal]:
    """Totales en `Decimal` (nunca `float`); los `None` no suman."""
    sumas = {i: Decimal("0") for i in tabla.columnas_total}
    for fila in tabla.filas:
        for i in tabla.columnas_total:
            valor = fila[i]
            if valor is None or isinstance(valor, bool):
                continue
            sumas[i] += valor if isinstance(valor, Decimal) else Decimal(str(valor))
    return sumas


def _columna_etiqueta(tabla: Tabla) -> int:
    """Columna donde va «Total»: la primera que no se totaliza (o la primera)."""
    return next((i for i in range(len(tabla.columnas)) if i not in tabla.columnas_total), 0)


def _fila_totales(tabla: Tabla) -> list[Any]:
    fila: list[Any] = [None] * len(tabla.columnas)
    for i, suma in _sumas(tabla).items():
        fila[i] = suma
    if _columna_etiqueta(tabla) not in tabla.columnas_total:
        fila[_columna_etiqueta(tabla)] = ETIQUETA_TOTAL
    return fila


_NO_PERMITIDO_HOJA = re.compile(r"[\[\]:*?/\\]")


def _xlsx(tabla: Tabla) -> bytes:
    from openpyxl.utils import get_column_letter

    _validar_totales(tabla)
    libro = libro_desde_filas(tabla.columnas, tabla.filas)
    hoja = libro.active
    hoja.title = (_NO_PERMITIDO_HOJA.sub(" ", tabla.titulo).strip() or "Datos")[:31]
    if tabla.columnas_total:
        ultima = len(tabla.filas) + 1  # fila 1 = cabeceras
        destino = ultima + 1
        etiqueta = _columna_etiqueta(tabla)
        if etiqueta not in tabla.columnas_total:
            escribir_texto(hoja, destino, etiqueta + 1, ETIQUETA_TOTAL)
        for i in tabla.columnas_total:
            if not tabla.filas:  # sin filas no hay rango: SUM(B2:B2) sería circular
                hoja.cell(row=destino, column=i + 1).value = 0
                continue
            letra = get_column_letter(i + 1)
            # Fórmula generada por el sistema, nunca con datos del usuario.
            escribir_formula(hoja, destino, i + 1, f"=SUM({letra}2:{letra}{ultima})")
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _csv(tabla: Tabla) -> bytes:
    _validar_totales(tabla)
    filas: list[Sequence[Any]] = list(tabla.filas)
    if tabla.columnas_total:
        filas.append(_fila_totales(tabla))
    return csv_desde_filas(tabla.columnas, filas)


def texto_pdf(valor: Any) -> str:
    """Texto de una celda del PDF, con formato colombiano y **escapado** para
    reportlab (un `<link>` escrito por un usuario se ve literal, no se interpreta)."""
    if valor is None:
        texto = ""
    elif isinstance(valor, bool):
        texto = "Sí" if valor else "No"
    elif isinstance(valor, Decimal):
        texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    elif isinstance(valor, int):
        texto = f"{valor:,}".replace(",", ".")
    elif isinstance(valor, datetime):
        texto = f"{a_local(valor):%d/%m/%Y %H:%M}"
    elif isinstance(valor, date):
        texto = f"{valor:%d/%m/%Y}"
    else:
        texto = str(valor)
    return escape(texto)


def _pdf(tabla: Tabla) -> bytes:
    # Importación perezosa: reportlab solo se carga al pedir un PDF (D2).
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _validar_totales(tabla)
    estilos = getSampleStyleSheet()
    celda = estilos["BodyText"].clone("celda", fontSize=8, leading=10)
    cabecera = celda.clone("cabecera", fontName="Helvetica-Bold")
    tamano = landscape(A4) if len(tabla.columnas) > 6 else A4

    datos = [[Paragraph(texto_pdf(c), cabecera) for c in tabla.columnas]]
    datos += [[Paragraph(texto_pdf(v), celda) for v in fila] for fila in tabla.filas]
    if tabla.columnas_total:
        datos.append([Paragraph(texto_pdf(v), cabecera) for v in _fila_totales(tabla)])

    cuadro = Table(datos, repeatRows=1)
    cuadro.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF4")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    def _pie(lienzo, documento) -> None:
        lienzo.saveState()
        lienzo.setFont("Helvetica", 7)
        lienzo.drawRightString(tamano[0] - 1.5 * cm, 1 * cm, f"Página {documento.page}")
        lienzo.restoreState()

    salida = io.BytesIO()
    documento = SimpleDocTemplate(
        salida,
        pagesize=tamano,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title=tabla.titulo,
        author="SGDA",
    )
    historia = [Paragraph(escape(tabla.titulo), estilos["Title"])]
    if tabla.nota:
        historia.append(Paragraph(escape(tabla.nota), estilos["Normal"]))
    historia += [Spacer(1, 0.4 * cm), cuadro]
    documento.build(historia, onFirstPage=_pie, onLaterPages=_pie)
    return salida.getvalue()


# --- HTTP -----------------------------------------------------------------------

_ASCII_SEGURO = re.compile(r"[^A-Za-z0-9._-]")


def _nombre_seguro(nombre: str) -> str:
    """Nombre de archivo sin rutas ni caracteres que rompan cabeceras."""
    base = nombre.replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(c for c in base if c.isprintable() and c not in "\"';").strip(" .")
    return base[:120] or "exportacion"


def disposicion_adjunto(nombre: str) -> str:
    """`Content-Disposition` de descarga [RFC 6266]: `filename` ASCII y `filename*`
    en UTF-8 (conserva tildes). Sin comillas, `;` ni saltos de línea."""
    limpio = _nombre_seguro(nombre)
    ascii_ = _ASCII_SEGURO.sub("_", limpio)
    return f"attachment; filename=\"{ascii_}\"; filename*=UTF-8''{quote(limpio, safe='')}"


def respuesta_http(resultado: ArchivoExportado | dict) -> Response:
    """200 con el archivo, o 202 con el trabajo [API 1.7], [API 1.8]."""
    if isinstance(resultado, dict):
        return JSONResponse(status_code=202, content=resultado)
    return Response(
        content=resultado.contenido,
        media_type=resultado.tipo_mime,
        headers={
            "Content-Disposition": disposicion_adjunto(resultado.nombre),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


__all__ = [
    "FORMATOS_PUBLICOS",
    "TIPO_TRABAJO",
    "UMBRAL_EXPORTACION_SYNC",
    "ArchivoExportado",
    "FormatoExportacion",
    "FuenteExportacion",
    "Solicitante",
    "Tabla",
    "exportar_o_encolar",
    "generar_archivo",
    "obtener_fuente",
    "registrar_fuente",
    "renderizar",
    "respuesta_http",
]
