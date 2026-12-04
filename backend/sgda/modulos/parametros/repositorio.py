"""Consultas y escrituras de `parametros` con SQLAlchemy [LT 5.2].

El repositorio no revisa permisos ni abre transacciones: solo arma consultas y
escrituras. Las reglas y la transacción las pone `servicio`.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from sgda.modulos.parametros.modelos import (
    Contrato,
    Periodo,
)

# --- Contrato -------------------------------------------------------------------


def contrato_vigente_en(db: Session, fecha: date) -> Contrato | None:
    """Contrato cuya vigencia cubre `fecha` (un solo contrato vigente por fecha)."""
    return db.execute(
        select(Contrato).where(
            Contrato.vigente_desde <= fecha,
            Contrato.vigente_hasta >= fecha,
        )
    ).scalar_one_or_none()


def contrato_mas_reciente(db: Session) -> Contrato | None:
    """El contrato de vigencia más reciente (para cuando no hay uno vigente a hoy)."""
    return db.execute(
        select(Contrato).order_by(Contrato.vigente_desde.desc(), Contrato.id.desc()).limit(1)
    ).scalar_one_or_none()


def contratos_que_traslapan(
    db: Session, desde: date, hasta: date, excluir_id: int | None = None
) -> Contrato | None:
    """Primer contrato cuya vigencia se traslapa con `[desde, hasta]` (si existe)."""
    consulta = select(Contrato).where(
        Contrato.vigente_desde <= hasta,
        Contrato.vigente_hasta >= desde,
    )
    if excluir_id is not None:
        consulta = consulta.where(Contrato.id != excluir_id)
    return db.execute(consulta.limit(1)).scalar_one_or_none()


# --- Periodos -------------------------------------------------------------------


def obtener_periodo(db: Session, periodo_id: int) -> Periodo | None:
    return db.get(Periodo, periodo_id)


def periodo_de_fecha(db: Session, fecha: date) -> Periodo | None:
    """Periodo cuyo rango `[desde, hasta]` contiene `fecha` (no se traslapan, así
    que hay a lo sumo uno)."""
    return db.execute(
        select(Periodo).where(Periodo.desde <= fecha, Periodo.hasta >= fecha)
    ).scalar_one_or_none()


def periodos_que_traslapan(
    db: Session, desde: date, hasta: date, excluir_id: int | None = None
) -> Periodo | None:
    """Primer periodo cuyo rango se traslapa con `[desde, hasta]` (si existe)."""
    consulta = select(Periodo).where(Periodo.desde <= hasta, Periodo.hasta >= desde)
    if excluir_id is not None:
        consulta = consulta.where(Periodo.id != excluir_id)
    return db.execute(consulta.limit(1)).scalar_one_or_none()


def consulta_periodos(
    db: Session,
    estado: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> Select:
    """Consulta de periodos con filtros opcionales, ordenada por fecha e id
    (lo más reciente primero). La ejecuta `paginar`."""
    consulta = select(Periodo)
    if estado is not None:
        consulta = consulta.where(Periodo.estado == estado)
    if desde is not None:
        consulta = consulta.where(Periodo.hasta >= desde)
    if hasta is not None:
        consulta = consulta.where(Periodo.desde <= hasta)
    return consulta.order_by(Periodo.desde.desc(), Periodo.id.desc())


def bloquear_periodo(db: Session, periodo_id: int) -> Periodo | None:
    """Toma el periodo con `FOR UPDATE` para cambiar su estado [LT 7.4]."""
    return db.execute(
        select(Periodo).where(Periodo.id == periodo_id).with_for_update()
    ).scalar_one_or_none()
