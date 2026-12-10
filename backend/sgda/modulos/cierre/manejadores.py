"""Manejadores de eventos de `cierre` (P9) y registro de sus trabajos.

El trabajador y la web auto-importan este módulo. Importar `trabajos` aquí hace que
los `@trabajos.manejador(...)` de `cruzar_periodo`/`revisar_periodo` queden
registrados [backend/README §2]. Las novedades operativas viven en `operativas.py`.
"""

from __future__ import annotations

from sgda.core import eventos

# Registra los manejadores de trabajo de cierre (cruzar_periodo, revisar_periodo).
from sgda.modulos.cierre import operativas, servicio, trabajos  # noqa: F401


@eventos.al(eventos.Evento.DATOS_TARDIOS_INCLUIDOS)
def al_datos_tardios(db, datos):
    """Datos tardíos incluidos -> encola la revisión del periodo (idempotente)."""
    servicio.al_datos_tardios_incluidos(db, datos)


@eventos.al(eventos.Evento.PETICION_REGISTRADA)
def al_peticion_registrada(db, datos):
    """`cambio_dieta_enviada` y `muchas_peticiones` (S-14)."""
    operativas.al_peticion_registrada(db, datos)


@eventos.al(eventos.Evento.PETICION_MODIFICADA)
def al_peticion_modificada(db, datos):
    """Reevalúa `muchas_peticiones` en la franja nueva y en la anterior."""
    operativas.al_peticion_modificada(db, datos)


@eventos.al(eventos.Evento.PETICION_CANCELADA)
def al_peticion_cancelada(db, datos):
    """Cierra sola `muchas_peticiones` si las peticiones bajan del límite (P9-D5)."""
    operativas.al_peticion_cancelada(db, datos)


@eventos.al(eventos.Evento.ENTREGA_MARCADA)
def al_entrega_marcada(db, datos):
    """`no_elaborada` o `no_entregada` (contrato de P5, §1.4)."""
    operativas.al_entrega_marcada(db, datos)


@eventos.al(eventos.Evento.LIMITE_ENVIO_PASADO)
def al_limite_envio_pasado(db, datos):
    """`envio_sin_confirmar` de la sección."""
    operativas.al_limite_envio_pasado(db, datos)


__all__ = []
