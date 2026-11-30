"""Esquema de `cierre` [MD 12] a nivel de metadata (FK a carga → grupo posterior)."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT

import sgda.modulos.cierre.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS = {"novedad", "novedad_destino", "seguimiento_novedad", "ajuste", "ajuste_detalle"}


def test_tablas_registradas():
    assert TABLAS <= set(Base.metadata.tables)


def test_novedad_unica_por_periodo_y_clave():
    tabla = Base.metadata.tables["novedad"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("periodo_id", "clave") in unicas


def test_ajuste_detalle_usa_bigint():
    assert isinstance(Base.metadata.tables["ajuste_detalle"].c.id.type, BIGINT)
