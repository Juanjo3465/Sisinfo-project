"""Esquema de `reporte` [MD 13] a nivel de metadata."""

from __future__ import annotations

import sgda.modulos.reportes.modelos  # noqa: F401
from sgda.core.db import Base


def test_reporte_registrado_con_check_de_tipo():
    tabla = Base.metadata.tables["reporte"]
    checks = [c for c in tabla.constraints if c.__class__.__name__ == "CheckConstraint"]
    assert len(checks) == 1
