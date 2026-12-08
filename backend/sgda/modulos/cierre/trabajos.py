"""Trabajos en segundo plano de `cierre` (P9): `cruzar_periodo` y `revisar_periodo`.

Este archivo NO lo auto-importa el trabajador; se importa desde `manejadores.py`
para que los `@manejador(...)` queden registrados [backend/README §2].
"""

from __future__ import annotations

from sgda.core import trabajos
from sgda.modulos.cierre import servicio


@trabajos.manejador("cruzar_periodo", reanudable=True)
def cruzar_periodo(db, trabajo, yo):
    """Cruce de cierre: crea novedades y deja el periodo en revisión (idempotente)."""
    return servicio.cruzar_periodo(db, trabajo, yo)


@trabajos.manejador("revisar_periodo", reanudable=True)
def revisar_periodo(db, trabajo, yo):
    """Revisión de datos tardíos (P9 T3): se implementa en T3; de momento no-op
    idempotente para no fallar si llega el evento antes de T3."""
    return servicio.revisar_periodo(db, trabajo, yo)


__all__ = ["cruzar_periodo", "revisar_periodo"]
