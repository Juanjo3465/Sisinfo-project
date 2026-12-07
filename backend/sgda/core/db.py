"""Motor, sesiones y transacción por caso de uso [LT 7.2].

Reglas que protegen a todos los paquetes:
- Una transacción por caso de uso, abierta y cerrada por `core`.
- Ningún módulo llama `commit()` ni `rollback()` a mano.
- `@caso_de_uso` confirma antes de responder y reintenta una vez ante deadlock.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from functools import wraps
from typing import Any

from sqlalchemy import MetaData, create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from sgda.core.config import ajustes

# Convención de nombres de restricciones para que Alembic genere nombres estables
# [guía B1 T4]. Prefijos del proyecto: ix_, ux_, ck_, fk_, pk_. Los nombres se
# recortan a 64 caracteres (límite de MySQL) con un sufijo de hash si hace falta,
# para que no colisionen ni se trunquen de forma inestable [guía B1 T7].
_LIMITE_NOMBRE = 64


def _recortar(nombre: str) -> str:
    if len(nombre) <= _LIMITE_NOMBRE:
        return nombre
    sufijo = "_" + hashlib.md5(nombre.encode()).hexdigest()[:8]  # noqa: S324 - no es seguridad
    return nombre[: _LIMITE_NOMBRE - len(sufijo)] + sufijo


def _cols(constraint) -> str:
    return "_".join(c.name for c in constraint.columns)


def _ref_fk(constraint) -> str:
    return list(constraint.elements)[0].target_fullname.split(".")[0]


# Los tokens de función se aplican a las restricciones ANÓNIMAS (índices por
# `unique=True`, claves foráneas) y permiten recortar a 64. Las restricciones con
# nombre explícito (CHECK, PK) usan la forma de cadena, que antepone la tabla para
# que el nombre sea único en el esquema (MySQL exige CHECK únicos por base).
CONVENCION_NOMBRES = {
    "ix": "%(nombre_ix)s",
    "uq": "%(nombre_ux)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "%(nombre_fk)s",
    "pk": "pk_%(table_name)s",
    "nombre_ix": lambda c, t: _recortar(f"ix_{t.name}_{_cols(c)}"),
    "nombre_ux": lambda c, t: _recortar(f"ux_{t.name}_{_cols(c)}"),
    "nombre_fk": lambda c, t: _recortar(f"fk_{t.name}_{_cols(c)}_{_ref_fk(c)}"),
}


class Base(DeclarativeBase):
    """Base declarativa de todos los modelos del backend."""

    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)


motor = create_engine(
    ajustes.url_bd,
    pool_size=10,
    max_overflow=5,
    pool_pre_ping=True,
    pool_recycle=280,
)
FabricaSesion = sessionmaker(motor, expire_on_commit=False)


def sesion_bd() -> Iterator[Session]:
    """Dependencia de FastAPI: entrega una sesión y la cierra al final."""
    with FabricaSesion() as db:
        yield db


def cerrar_lectura(db: Session) -> None:
    """Cierra una transacción implícita de solo lectura (autobegin) antes de ejecutar
    una operación externa y abrir luego la transacción de escritura."""
    if db.in_transaction():
        db.rollback()


# Código de MySQL para un deadlock detectado (se reintenta una vez).
CODIGO_DEADLOCK = 1213


def _es_deadlock(error: OperationalError) -> bool:
    return getattr(error.orig, "args", [None])[0] == CODIGO_DEADLOCK


def caso_de_uso[F: Callable[..., Any]](funcion: F) -> F:
    """Abre la transacción, la confirma antes de responder y reintenta una vez
    ante un deadlock de MySQL (error 1213) [LT 7.2].

    REGLA — nada de efectos externos irreversibles dentro de un caso de uso.
    Ante un deadlock la función se ejecuta DOS veces, y una transacción puede
    revertirse: si el primer intento ya envió un correo, subió un archivo a
    S3/MinIO o llamó a otro sistema, ese efecto ya salió y no se puede deshacer.
    Dentro de un `@caso_de_uso` solo se escribe en la base de datos.

    Para cualquier efecto externo se publica un EVENTO (`eventos.publicar`, T11):
    se inserta en una tabla dentro de la misma transacción y el trabajador lo
    procesa DESPUÉS del commit; si la transacción se revierte, el evento tampoco
    existe. Así el efecto externo ocurre una sola vez y solo si el caso de uso
    terminó bien.
    """

    @wraps(funcion)
    def envoltura(db: Session, *args: Any, **kwargs: Any) -> Any:
        for intento in (1, 2):
            try:
                with db.begin():
                    return funcion(db, *args, **kwargs)
            except OperationalError as error:
                if intento == 1 and _es_deadlock(error):
                    continue
                raise
        return None  # pragma: no cover — inalcanzable; el bucle siempre retorna o lanza

    return envoltura  # type: ignore[return-value]
