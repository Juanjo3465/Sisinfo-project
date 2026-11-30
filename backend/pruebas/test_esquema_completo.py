"""Con todos los grupos de modelos definidos, todas las FK resuelven y se pueden
crear las **70 tablas** del modelo [MD 3]. La migración única (grupo 9) hará lo
mismo con Alembic; aquí se valida el esquema completo con `create_all`.
"""

from __future__ import annotations

from sqlalchemy import text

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


def test_ningun_nombre_de_restriccion_o_indice_supera_64(motor_mysql, esquema_creable):
    # Recorre information_schema tras crear las 70 tablas: ningún nombre de
    # restricción ni de índice pasa de 64 (límite de MySQL). Cubre todos los casos,
    # incluidos los nombres explícitos (CHECK, PK, UK e índices nombrados).
    consultas = (
        "SELECT constraint_name FROM information_schema.table_constraints "
        "WHERE constraint_schema = DATABASE()",
        "SELECT constraint_name FROM information_schema.check_constraints "
        "WHERE constraint_schema = DATABASE()",
        "SELECT DISTINCT index_name FROM information_schema.statistics "
        "WHERE table_schema = DATABASE()",
    )
    nombres: list[str] = []
    with motor_mysql.connect() as con:
        for consulta in consultas:
            nombres += [fila[0] for fila in con.execute(text(consulta)) if fila[0]]
    largos = sorted(n for n in nombres if len(n) > 64)
    assert not largos, f"nombres de más de 64 caracteres: {largos}"
