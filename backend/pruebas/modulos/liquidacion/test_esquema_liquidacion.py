"""Esquema de `liquidacion` [MD 13] a nivel de metadata."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT

import sgda.modulos.liquidacion.modelos  # noqa: F401
from sgda.core.db import Base


def test_servicio_prestado_bigint_y_clave_origen_unica():
    tabla = Base.metadata.tables["servicio_prestado"]
    assert isinstance(tabla.c.id.type, BIGINT)
    assert tabla.c.clave_origen.unique is True


def test_servicio_prestado_tiene_check_de_una_referencia():
    tabla = Base.metadata.tables["servicio_prestado"]
    checks = {
        str(c.sqltext) for c in tabla.constraints if c.__class__.__name__ == "CheckConstraint"
    }
    assert any("is not null" in texto for texto in checks)


def test_liquidacion_unica_por_periodo_y_estado():
    tabla = Base.metadata.tables["liquidacion"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("periodo_id", "estado") in unicas
