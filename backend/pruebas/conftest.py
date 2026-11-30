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
