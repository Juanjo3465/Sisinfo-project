"""Esquema de `convenios` [MD 10] a nivel de metadata (FK a fila_carga → grupo
posterior; la creación real va en la migración final).
"""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

import sgda.modulos.convenios.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS_CONVENIOS = {
    "medico",
    "servicio_medico",
    "convenio",
    "cupo_comida",
    "fecha_especial",
    "festivo",
    "cambio_convenio",
}


def test_tablas_registradas():
    assert TABLAS_CONVENIOS <= set(Base.metadata.tables)


def test_convenio_unico_por_medico_y_mes():
    tabla = Base.metadata.tables["convenio"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("medico_id", "mes") in unicas


def test_cambio_convenio_tiene_dos_checks():
    tabla = Base.metadata.tables["cambio_convenio"]
    checks = [c for c in tabla.constraints if c.__class__.__name__ == "CheckConstraint"]
    assert len(checks) == 2
