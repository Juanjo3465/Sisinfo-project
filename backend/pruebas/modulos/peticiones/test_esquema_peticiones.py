"""Esquema de `peticion_extra` [MD 8] a nivel de metadata. Los únicos condicionales
se prueban de verdad en el create_all completo (grupo 8).
"""

from __future__ import annotations

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT

import sgda.modulos.peticiones.modelos  # noqa: F401
from sgda.core.db import Base


def test_tabla_registrada_y_bigint():
    tabla = Base.metadata.tables["peticion_extra"]
    assert isinstance(tabla.c.id.type, BIGINT)


def test_claves_condicionales_son_generadas_y_unicas():
    tabla = Base.metadata.tables["peticion_extra"]
    assert tabla.c.clave_unica.computed is not None
    assert tabla.c.clave_cambio_dieta.computed is not None
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("clave_unica",) in unicas
    assert ("clave_cambio_dieta",) in unicas
