"""Reglas de negocio puras de `convenios` (sin BD ni HTTP) [MD 10], [API 10].

Los supuestos por confirmar (S-01 a S-04) viven aquí como constantes y funciones con
nombre explícito para que sean fáciles de cambiar cuando el cliente responda [LT 13.7].
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection
from datetime import date

from sgda.core.errores import DatosInvalidos

# --- Supuestos configurables [SUP S-01, S-02] -----------------------------------

# S-01: el cupo de días hábiles y las fechas especiales de fin de semana/festivo se suman.
FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO: bool = True

# S-02: las fechas especiales ("Fechas Sábados y Domingos Turnos Diurnos") solo dan almuerzo.
FRANJA_FECHA_ESPECIAL_POR_DEFECTO: str = "Almuerzo"

# --- Valores permitidos [MD 10] -------------------------------------------------

ESTADOS_CONVENIO = frozenset({"vigente", "terminado"})
TIPOS_MENU = frozenset({"normal", "vegetariano"})
TIPOS_CAMBIO = frozenset(
    {
        "creado",
        "cupos",
        "fechas_especiales",
        "tipo_menu",
        "servicio",
        "observaciones",
        "terminado",
    }
)
ORIGENES_CAMBIO = frozenset({"formulario", "excel"})

_RE_ESPACIOS = re.compile(r"\s+")
_RE_MES_ISO = re.compile(r"^(\d{4})-(\d{2})(?:-01)?$")
_RE_MES_ISO_EN_TEXTO = re.compile(r"(?<!\d)(20\d{2})[-_/](\d{1,2})(?![-_/\d])")
_RE_MES_MM_AAAA_EN_TEXTO = re.compile(r"(?<!\d[-_/])(?<!\d)(\d{1,2})[-_/](20\d{2})(?!\d)")

_MESES_ESPANOL: dict[str, int] = {
    "enero": 1,
    "ene": 1,
    "febrero": 2,
    "feb": 2,
    "marzo": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "mayo": 5,
    "may": 5,
    "junio": 6,
    "jun": 6,
    "julio": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "septiembre": 9,
    "setiembre": 9,
    "sep": 9,
    "sept": 9,
    "octubre": 10,
    "oct": 10,
    "noviembre": 11,
    "nov": 11,
    "diciembre": 12,
    "dic": 12,
}

_RE_MES_NOMBRE_ANIO = re.compile(
    r"(?<![a-z])("
    + "|".join(sorted(_MESES_ESPANOL, key=len, reverse=True))
    + r")(?:\s*(?:de|del)?\s*|[-_/]+)(20\d{2})(?!\d)"
)


def normalizar_texto_sin_tildes(valor: str) -> str:
    """Minúsculas, sin tildes/diacríticos y sin espacios sobrantes."""
    limpio = _RE_ESPACIOS.sub(" ", valor.strip())
    descompuesto = unicodedata.normalize("NFKD", limpio)
    sin_marcas = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_marcas.lower()


def normalizar_mes(valor: str | date, *, campo: str = "mes") -> date:
    """Convierte `AAAA-MM` (o `date`) al primer día del mes (`DATE`) [MD 10]."""
    if isinstance(valor, date):
        return date(valor.year, valor.month, 1)
    texto = valor.strip() if isinstance(valor, str) else ""
    m = _RE_MES_ISO.match(texto)
    if not m:
        raise DatosInvalidos(
            {campo: "El mes debe tener el formato AAAA-MM (por ejemplo, 2026-06)."}
        )
    anio = int(m.group(1))
    mes = int(m.group(2))
    if not (2000 <= anio <= 2100) or not (1 <= mes <= 12):
        raise DatosInvalidos({campo: "El mes indicado no es válido."})
    return date(anio, mes, 1)


def formatear_mes(mes: date) -> str:
    """Serializa el primer día del mes como `AAAA-MM` [API 10]."""
    return f"{mes.year:04d}-{mes.month:02d}"


def normalizar_documento(valor: str, *, campo: str = "documento") -> str:
    """Conserva el documento siempre como texto, preservando ceros a la izquierda [MD 10.1]."""
    texto = valor.strip() if isinstance(valor, str) else ""
    if not texto:
        raise DatosInvalidos({campo: "El documento del médico es obligatorio."})
    if len(texto) > 20:
        raise DatosInvalidos({campo: "El documento no puede superar 20 caracteres."})
    return texto


def normalizar_nombre_completo(valor: str, *, campo: str = "nombre_completo") -> str:
    """Mayúsculas y sin espacios sobrantes [MD 10 `medico`]."""
    texto = _RE_ESPACIOS.sub(" ", valor.strip()).upper() if isinstance(valor, str) else ""
    if not texto:
        raise DatosInvalidos({campo: "El nombre completo del médico es obligatorio."})
    if len(texto) > 120:
        raise DatosInvalidos({campo: "El nombre no puede superar 120 caracteres."})
    return texto


def normalizar_nombre_servicio(valor: str, *, campo: str = "servicio_medico") -> str:
    """Limpia espacios sobrantes del nombre de la especialidad médica (`servicio_medico`)."""
    texto = _RE_ESPACIOS.sub(" ", valor.strip()) if isinstance(valor, str) else ""
    if not texto:
        raise DatosInvalidos({campo: "El nombre de la especialidad médica es obligatorio."})
    if len(texto) > 120:
        raise DatosInvalidos({campo: "La especialidad no puede superar 120 caracteres."})
    return texto


def clave_servicio_medico(valor: str) -> str:
    """Clave normalizada sin tildes ni mayúsculas para comparar especialidades [MD 10]."""
    return normalizar_texto_sin_tildes(valor)


def es_dia_habil(fecha: date, festivos_activos: Collection[date]) -> bool:
    """Verdadero si `fecha` es lunes a viernes y no está en `festivos_activos` [MD 10]."""
    if fecha.weekday() >= 5:
        return False
    return fecha not in festivos_activos


def validar_fecha_especial(
    fecha: date,
    mes: date,
    festivos_activos: Collection[date],
    *,
    campo: str = "fechas_especiales",
) -> None:
    """Exige que una fecha especial pertenezca al mes del convenio y sea sábado,
    domingo o festivo activo [MD 10], [SUP S-01, S-02, S-03]."""
    mes_norm = normalizar_mes(mes)
    if fecha.year != mes_norm.year or fecha.month != mes_norm.month:
        raise DatosInvalidos(
            {
                campo: (
                    f"La fecha especial {fecha.isoformat()} no pertenece al mes "
                    f"{formatear_mes(mes_norm)}."
                )
            }
        )
    if es_dia_habil(fecha, festivos_activos):
        raise DatosInvalidos(
            {
                campo: (
                    f"La fecha {fecha.isoformat()} es día hábil; las fechas especiales "
                    "solo aplican a sábados, domingos o festivos."
                )
            }
        )


def calcular_cupo_total_franja(cupo_habil: int, fechas_especiales_franja: int) -> int:
    """Total posible de comidas en el mes para una franja según S-01."""
    if FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO:
        return cupo_habil + fechas_especiales_franja
    return cupo_habil


def deducir_mes_desde_texto(texto: str) -> date | None:
    """Sugiere el mes (`YYYY-MM-01`) a partir del nombre de archivo o de hoja
    (ej. «Listado de Alimentación JUNIO 2026», «Novedad 1 Alimentación Marzo 2026»)
    [SUP S-04]. Devuelve `None` si no encuentra un mes reconocible."""
    if not texto:
        return None
    normalizado = normalizar_texto_sin_tildes(texto)
    m_nombre = _RE_MES_NOMBRE_ANIO.search(normalizado)
    if m_nombre:
        mes_num = _MESES_ESPANOL[m_nombre.group(1)]
        anio = int(m_nombre.group(2))
        return date(anio, mes_num, 1)
    m_iso = _RE_MES_ISO_EN_TEXTO.search(normalizado)
    if m_iso:
        anio = int(m_iso.group(1))
        mes_num = int(m_iso.group(2))
        if 1 <= mes_num <= 12:
            return date(anio, mes_num, 1)
    m_mm_aaaa = _RE_MES_MM_AAAA_EN_TEXTO.search(normalizado)
    if m_mm_aaaa:
        mes_num = int(m_mm_aaaa.group(1))
        anio = int(m_mm_aaaa.group(2))
        if 1 <= mes_num <= 12:
            return date(anio, mes_num, 1)
    return None
