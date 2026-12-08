"""Manejadores de eventos de `cierre` (P9) y registro de sus trabajos.

El trabajador y la web auto-importan este módulo. Importar `trabajos` aquí hace que
los `@trabajos.manejador(...)` de `cruzar_periodo`/`revisar_periodo` queden
registrados [backend/README §2]. Los manejadores de eventos operativos (crear las
novedades de operación, autocerrar, encolar la revisión) se agregan en T2 y T3.
"""

from __future__ import annotations

from sgda.core import eventos

# Registra los manejadores de trabajo de cierre (cruzar_periodo, revisar_periodo).
from sgda.modulos.cierre import servicio, trabajos  # noqa: F401


@eventos.al(eventos.Evento.DATOS_TARDIOS_INCLUIDOS)
def al_datos_tardios(db, datos):
    """Datos tardíos incluidos -> encola la revisión del periodo (idempotente)."""
    servicio.al_datos_tardios_incluidos(db, datos)


@eventos.al(eventos.Evento.PETICION_CANCELADA)
def al_peticion_cancelada(db, datos):
    """Cancelación de petición -> autocierre de `muchas_peticiones` si procede."""
    servicio.al_peticion_cancelada(db, datos)


__all__ = []
