"""Manejadores de eventos de `consumos_medicos` (P7) [API 17], [LT 6].

Al importarse (lo hacen `main.py` y `trabajador.py`), suscribe `@eventos.al(CONVENIO_ACTUALIZADO)`.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.modulos.consumos_medicos import servicio


def _mes_desde_evento(datos: dict) -> date | None:
    crudo = datos.get("mes") or datos.get("fecha")
    if not isinstance(crudo, str):
        return None
    partes = crudo.strip().split("-")
    if len(partes) >= 2:
        try:
            return date(int(partes[0]), int(partes[1]), 1)
        except ValueError:
            return None
    return None


@eventos.al(eventos.Evento.CONVENIO_ACTUALIZADO)
def al_actualizar_convenio(db: Session, datos: dict) -> None:
    """Recalcula `estado_convenio` y `convenio_id` de las comidas del mes en periodos
    **no aprobados** (`abierto` o `en_revision`), de forma idempotente [CL-05].

    Soporta tanto cambios de un convenio individual (`medico_id` presente) como cambios
    de festivos del mes (`medico_id` ausente, `es_festivo = True`).
    """
    mes = _mes_desde_evento(datos)
    if mes is None:
        return
    medico_id = datos.get("medico_id")
    servicio.recalcular_comidas_mes(
        db,
        mes,
        medico_id=int(medico_id) if medico_id is not None else None,
    )
