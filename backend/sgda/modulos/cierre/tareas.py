"""Tareas programadas de `cierre` (P9). El trabajador auto-importa este módulo, así
que la `@tareas.programada` queda registrada [backend/README §2], TP-04.
"""

from __future__ import annotations

from datetime import datetime

from sgda.core import tareas
from sgda.modulos.cierre import servicio


@tareas.programada("cerrar_periodos")
def cerrar_periodos(ahora: datetime) -> None:
    """Cierra a las 00:05 (Bogotá) los periodos vencidos sin cargas aplicando (D4)."""
    servicio.cerrar_periodos_vencidos(ahora=ahora)


__all__ = ["cerrar_periodos"]
