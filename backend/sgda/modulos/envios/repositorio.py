"""Acceso a datos de `envio` (dueño: P5). Sin reglas de negocio."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, false, select
from sqlalchemy.orm import Session

from .modelos import Envio


def envio_por_id(db: Session, envio_id: int) -> Envio | None:
    return db.get(Envio, envio_id)


def ultimo_envio_de_seccion(
    db: Session, fecha: date, franja_id: int, seccion_id: int
) -> Envio | None:
    return db.scalars(
        select(Envio)
        .where(
            Envio.fecha == fecha,
            Envio.franja_id == franja_id,
            Envio.seccion_id == seccion_id,
        )
        .order_by(Envio.id.desc())
        .limit(1)
    ).first()


def crear_envio(db: Session, **campos) -> Envio:
    envio = Envio(**campos)
    db.add(envio)
    db.flush()
    return envio


def consulta_listado(filtros, secciones_q: list[int] | None) -> Select:
    """Consulta de `GET /envios` ya ordenada (fecha e id) [LT 9.4 regla 7].

    `filtros` puede ser el esquema de la API o el `FiltrosDueno` de P8: se leen con
    `getattr`, así que un atributo ausente cuenta como filtro vacío."""
    consulta = select(Envio)
    if filtros.desde is not None:
        consulta = consulta.where(Envio.fecha >= filtros.desde)
    if filtros.hasta is not None:
        consulta = consulta.where(Envio.fecha <= filtros.hasta)
    for campo, columna in (
        ("franja_id", Envio.franja_id),
        ("servicio_id", Envio.servicio_id),
        ("seccion_id", Envio.seccion_id),
        ("modo", Envio.modo),
        ("origen", Envio.origen),
    ):
        valor = getattr(filtros, campo, None)
        if valor is not None:
            consulta = consulta.where(columna == valor)
    tardio = getattr(filtros, "tardio", None)
    if tardio is not None:
        consulta = consulta.where(Envio.tardio.is_(tardio))
    if secciones_q is not None:
        consulta = consulta.where(Envio.seccion_id.in_(secciones_q) if secciones_q else false())
    return consulta.order_by(Envio.fecha.desc(), Envio.id.desc())
