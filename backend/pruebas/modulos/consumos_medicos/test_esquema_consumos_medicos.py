"""Esquema de `consumos_medicos` [MD 11] a nivel de metadata (FK a fila_carga →
grupo posterior; la creación real va en la migración final).
"""

from __future__ import annotations

from sqlalchemy.dialects.mysql import BIGINT

import sgda.modulos.consumos_medicos.modelos  # noqa: F401
import sgda.modulos.convenios.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS = {"marcacion", "comida_medico", "cambio_comida"}


def test_tablas_registradas():
    assert TABLAS <= set(Base.metadata.tables)


def test_marcacion_usa_bigint():
    assert isinstance(Base.metadata.tables["marcacion"].c.id.type, BIGINT)


def test_comida_medico_liquidable_es_generada():
    columna = Base.metadata.tables["comida_medico"].c.liquidable
    assert columna.computed is not None


def test_comida_medico_unica_por_medico_fecha_franja():
    tabla = Base.metadata.tables["comida_medico"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if uc.__class__.__name__ == "UniqueConstraint"
    }
    assert ("medico_id", "fecha", "franja_id") in unicas
    assert ("marcacion_id",) in unicas
