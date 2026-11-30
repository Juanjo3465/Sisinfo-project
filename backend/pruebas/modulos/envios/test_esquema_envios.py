"""Esquema de `envio` [MD 9] a nivel de metadata."""

from __future__ import annotations

import sgda.modulos.envios.modelos  # noqa: F401
from sgda.core.db import Base


def test_envio_registrado_con_sus_checks():
    tabla = Base.metadata.tables["envio"]
    assert "envio" in Base.metadata.tables
    checks = [c for c in tabla.constraints if c.__class__.__name__ == "CheckConstraint"]
    assert len(checks) == 2
