"""Esquema de `archivos` y `cargas` [MD 5] a nivel de metadata."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT

import sgda.modulos.archivos.modelos  # noqa: F401
import sgda.modulos.cargas.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS = {"archivo", "carga", "carga_archivo", "carga_alcance", "fila_carga", "observacion_carga"}


def test_tablas_registradas():
    assert TABLAS <= set(Base.metadata.tables)


def test_fila_carga_bigint_y_unica_por_carga_y_numero():
    tabla = Base.metadata.tables["fila_carga"]
    assert isinstance(tabla.c.id.type, BIGINT)
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("carga_id", "numero_fila") in unicas
