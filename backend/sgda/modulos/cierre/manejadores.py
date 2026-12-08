"""Manejadores de eventos de `cierre` (P9) y registro de sus trabajos.

El trabajador y la web auto-importan este módulo. Importar `trabajos` aquí hace que
los `@trabajos.manejador(...)` de `cruzar_periodo`/`revisar_periodo` queden
registrados [backend/README §2]. Los manejadores de eventos operativos (crear las
novedades de operación, autocerrar, encolar la revisión) se agregan en T2 y T3.
"""

from __future__ import annotations

# Registra los manejadores de trabajo de cierre (cruzar_periodo, revisar_periodo).
from sgda.modulos.cierre import trabajos  # noqa: F401

__all__ = []
