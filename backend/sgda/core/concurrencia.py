"""Ayudas de concurrencia para cambios de estado [LT 7.4].

Bloqueo pesimista (`SELECT ... FOR UPDATE`) y mensajes de conflicto legibles.

ORDEN FIJO DE BLOQUEO [LT 7.4 regla 2]: cuando un caso de uso bloquea filas de
varias tablas, pide los `FOR UPDATE` siempre en este orden para evitar deadlocks:

    periodo  ->  version  ->  envio  ->  registros

Reglas relacionadas: bloquear primero y validar después (regla 1); bloquear solo
por clave primaria o índice único (regla 3); nunca fallar en silencio: 409 con
quién, qué y cuándo (regla 5).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.db import Base
from sgda.core.tiempo import a_local

# Orden fijo de bloqueo, como referencia para los casos de uso [LT 7.4 regla 2].
ORDEN_BLOQUEO = ("periodo", "version", "envio", "registros")


def bloquear[M: Base](db: Session, modelo: type[M], id_: int) -> M:
    """Bloquea una fila por clave primaria con `SELECT ... FOR UPDATE`.

    Bloquea solo por clave primaria para no bloquear media tabla [LT 7.4 regla 3].
    Lanza `NoResultFound` si la fila no existe (el caso de uso lo traduce a 404).
    """
    return db.execute(select(modelo).where(modelo.id == id_).with_for_update()).scalar_one()


def mensaje_conflicto(que: str, quien: str, cuando: datetime, accion: str = "confirmado") -> str:
    """Arma el texto de un 409 legible [LT 7.4 regla 5].

    Ejemplo: `mensaje_conflicto("Este piso", "J. Ríos", cuando)` ->
    "Este piso ya fue confirmado por J. Ríos a las 12:48." La hora es la de Bogotá.
    """
    hora = a_local(cuando).strftime("%H:%M")
    return f"{que} ya fue {accion} por {quien} a las {hora}."
