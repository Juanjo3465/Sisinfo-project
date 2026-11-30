"""Fixtures compartidas de las pruebas.

Las pruebas de integración corren contra **MySQL en Docker**, no SQLite, porque
hay que probar bloqueos y restricciones [LT 13.2]. La conexión se toma de la
variable de entorno `SGDA_TEST_BD_URL`. Si no está definida o MySQL no responde,
esas pruebas se omiten (skip) y las unitarias siguen corriendo.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Importa todos los modelos para que Base.metadata tenga las 70 tablas en cualquier
# prueba que use `esquema_creable`, sin depender de qué otros módulos de prueba se
# recolecten. (pruebas/ no lo revisa import-linter.)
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

URL_BD_PRUEBAS = os.environ.get("SGDA_TEST_BD_URL")


@pytest.fixture(scope="session")
def motor_mysql():
    if not URL_BD_PRUEBAS:
        pytest.skip("SGDA_TEST_BD_URL no definido; se omiten las pruebas con MySQL")
    motor = create_engine(URL_BD_PRUEBAS, pool_pre_ping=True)
    try:
        with motor.connect() as con:
            con.execute(text("SELECT 1"))
    except Exception as error:  # noqa: BLE001
        motor.dispose()
        pytest.skip(f"MySQL de pruebas no disponible: {error}")
    yield motor
    motor.dispose()


@pytest.fixture(scope="session")
def fabrica_sesion_pruebas(motor_mysql):
    return sessionmaker(motor_mysql, expire_on_commit=False)


def _tablas_creables():
    """Tablas de `Base.metadata` cuyas FK resuelven con lo ya definido.

    A medida que se agregan grupos de T7, `Base.metadata` acumula tablas de otros
    módulos que aún referencian tablas no definidas (FK por texto). Estas no se
    pueden crear todavía: se excluyen para que `create_all` del subconjunto siga
    funcionando. La migración única final (grupo 9) crea las 70 juntas.
    """
    from sgda.core.db import Base

    presentes = set(Base.metadata.tables)
    creable = dict.fromkeys(presentes, True)
    cambio = True
    while cambio:
        cambio = False
        for tabla in Base.metadata.tables.values():
            if not creable[tabla.name]:
                continue
            for fk in tabla.foreign_keys:
                destino = fk.target_fullname.split(".")[0]
                if not creable.get(destino, False):
                    creable[tabla.name] = False
                    cambio = True
                    break
    # No se usa `sorted_tables`: resolvería las FK (y fallaría con las aún no
    # definidas). `create_all` ordena el subconjunto cerrado por su cuenta.
    return [t for t in Base.metadata.tables.values() if creable.get(t.name)]


def crear_esquema_creable(motor):
    """Crea el subconjunto creable y devuelve los nombres creados."""
    from sgda.core.db import Base

    tablas = _tablas_creables()
    Base.metadata.drop_all(motor, tables=tablas)
    Base.metadata.create_all(motor, tables=tablas)
    return {t.name for t in tablas}


def borrar_esquema_creable(motor):
    from sgda.core.db import Base

    Base.metadata.drop_all(motor, tables=_tablas_creables())


@pytest.fixture
def esquema_creable(motor_mysql):
    """Crea el esquema creable (todo lo definido cuyas FK resuelven) y lo borra al
    final. Devuelve el conjunto de nombres creados."""
    nombres = crear_esquema_creable(motor_mysql)
    yield nombres
    borrar_esquema_creable(motor_mysql)
