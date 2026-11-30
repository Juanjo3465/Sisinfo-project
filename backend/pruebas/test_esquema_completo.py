"""Con todos los grupos de modelos definidos, todas las FK resuelven y se pueden
crear las **70 tablas** del modelo [MD 3]. La migración única (grupo 9) hará lo
mismo con Alembic; aquí se valida el esquema completo con `create_all`.
"""

from __future__ import annotations

# Importa todos los modelos (registra las 70 tablas en Base.metadata).
import sgda.core.modelos  # noqa: F401
import sgda.modulos.acceso.modelos  # noqa: F401
import sgda.modulos.archivos.modelos  # noqa: F401
import sgda.modulos.auditoria.modelos  # noqa: F401
import sgda.modulos.cargas.modelos  # noqa: F401
import sgda.modulos.cierre.modelos  # noqa: F401
import sgda.modulos.consumos_medicos.modelos  # noqa: F401
import sgda.modulos.convenios.modelos  # noqa: F401
import sgda.modulos.envios.modelos  # noqa: F401
import sgda.modulos.liquidacion.modelos  # noqa: F401
import sgda.modulos.parametros.modelos  # noqa: F401
import sgda.modulos.peticiones.modelos  # noqa: F401
import sgda.modulos.programacion.modelos  # noqa: F401
import sgda.modulos.reportes.modelos  # noqa: F401
from sgda.core.db import Base

TOTAL_TABLAS = 70


def test_metadata_tiene_las_70_tablas():
    assert len(Base.metadata.tables) == TOTAL_TABLAS


def test_create_all_crea_las_70_tablas(esquema_creable):
    # Con todo definido, el subconjunto creable son las 70; create_all valida que
    # todas las FK resuelven, los nombres de restricción no colisionan y las
    # columnas generadas (únicos condicionales, liquidable) son SQL válido.
    assert len(esquema_creable) == TOTAL_TABLAS
