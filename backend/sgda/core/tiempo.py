"""Tiempo y zonas horarias [MD 1], [API 1.1].

Regla del modelo: los instantes se guardan en UTC (`DATETIME(6)`, columnas que
terminan en `_en`); las fechas de servicio son `DATE` locales de Bogotá. Este
módulo es la ÚNICA fuente de "ahora", para poder sustituirla en las pruebas.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from sgda.core.config import ajustes

ZONA_LOCAL = ZoneInfo(ajustes.zona_horaria)


def ahora_utc() -> datetime:
    """Instante actual en UTC (con zona). Punto único de 'ahora'."""
    return datetime.now(UTC)


def a_local(instante: datetime) -> datetime:
    """Convierte un instante a la zona local de Bogotá.

    Un instante sin zona se interpreta como UTC (así se guardan en la base).
    """
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    return instante.astimezone(ZONA_LOCAL)


def fecha_local(instante: datetime) -> date:
    """Fecha de servicio (día local de Bogotá) de un instante."""
    return a_local(instante).date()


def inicio_del_dia_local(fecha: date) -> datetime:
    """Instante en UTC correspondiente a las 00:00 de Bogotá de esa fecha."""
    inicio_local = datetime.combine(fecha, time.min, tzinfo=ZONA_LOCAL)
    return inicio_local.astimezone(UTC)


def a_iso_utc(instante: datetime | None) -> str | None:
    """Serializa un instante en ISO-8601 UTC con sufijo `Z` [API 1.1]."""
    if instante is None:
        return None
    if instante.tzinfo is None:
        utc = instante.replace(tzinfo=UTC)
    else:
        utc = instante.astimezone(UTC)
    return utc.isoformat().replace("+00:00", "Z")
