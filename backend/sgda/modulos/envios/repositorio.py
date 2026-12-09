"""Acceso a datos de `envio` (dueño: P5). Sin reglas de negocio."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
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
