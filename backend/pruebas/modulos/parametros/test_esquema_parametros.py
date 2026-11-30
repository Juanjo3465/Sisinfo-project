"""Esquema de `parametros` [MD 6]. Como sus FK apuntan a usuario (acceso) y trabajo
(core), `create_all` funciona junto con core + auditoria + acceso.
"""

from __future__ import annotations

# Registra las tablas.
import sgda.core.modelos  # noqa: F401
import sgda.modulos.acceso.modelos  # noqa: F401
import sgda.modulos.auditoria.modelos  # noqa: F401
import sgda.modulos.parametros.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS_PARAMETROS = {
    "contrato",
    "vigencia_presupuestal",
    "menu_dieta",
    "costo",
    "incremento_precio",
    "impuesto",
    "menu_franja",
    "franja",
    "horario_franja",
    "regla_franja",
    "periodo",
    "cambio_periodo",
}


def test_tablas_registradas():
    assert TABLAS_PARAMETROS <= set(Base.metadata.tables)


def test_menu_dieta_nombre_normalizado_es_columna_generada():
    columna = Base.metadata.tables["menu_dieta"].c.nombre_normalizado
    assert columna.computed is not None


def test_periodo_tiene_tres_checks():
    tabla = Base.metadata.tables["periodo"]
    checks = [c for c in tabla.constraints if c.__class__.__name__ == "CheckConstraint"]
    assert len(checks) == 3


def test_create_all_crea_el_esquema_con_parametros(esquema_creable):
    # create_all valida que todo compila, que las FK resuelven y que los nombres de
    # restricción no colisionan. `esquema_creable` devuelve las tablas creadas.
    assert TABLAS_PARAMETROS <= esquema_creable
