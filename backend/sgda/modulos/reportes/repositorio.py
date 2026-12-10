"""Consultas de la tabla `reporte` [MD 13]. Sin reglas de negocio [LT 5.2]."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session

from sgda.modulos.reportes.modelos import Reporte


def bloquear_fotos(db: Session, periodo_id: int, tipo: str) -> list[Reporte]:
    """Fotos de `(periodo_id, tipo)` con `SELECT … FOR UPDATE` sobre el índice
    `ix_reporte_periodo_tipo` (D8). En REPEATABLE READ bloquea también el hueco del
    índice: dos transacciones que guardan la primera foto del mismo periodo se
    serializan (una espera o MySQL la aborta por deadlock y se reintenta)."""
    consulta = (
        select(Reporte)
        .where(Reporte.periodo_id == periodo_id, Reporte.tipo == tipo)
        .order_by(Reporte.id)
        .with_for_update()
    )
    return list(db.scalars(consulta))


def quitar_vigencia(db: Session, periodo_id: int, tipo: str) -> None:
    db.execute(
        update(Reporte)
        .where(Reporte.periodo_id == periodo_id, Reporte.tipo == tipo, Reporte.vigente.is_(True))
        .values(vigente=False)
    )


def agregar(db: Session, reporte: Reporte) -> Reporte:
    db.add(reporte)
    db.flush()
    return reporte


def obtener(db: Session, reporte_id: int) -> Reporte | None:
    return db.get(Reporte, reporte_id)


def consulta_historial(
    *,
    tipo: str | None,
    periodo_id: int | None,
    desde: date | None,
    hasta: date | None,
) -> Select:
    """Fotos guardadas, de la más reciente a la más antigua (orden estable por `id`).
    El rango filtra fotos cuyo `desde`..`hasta` se cruza con el pedido."""
    consulta = select(Reporte)
    if tipo is not None:
        consulta = consulta.where(Reporte.tipo == tipo)
    if periodo_id is not None:
        consulta = consulta.where(Reporte.periodo_id == periodo_id)
    if desde is not None:
        consulta = consulta.where(Reporte.hasta >= desde)
    if hasta is not None:
        consulta = consulta.where(Reporte.desde <= hasta)
    return consulta.order_by(Reporte.generado_en.desc(), Reporte.id.desc())
