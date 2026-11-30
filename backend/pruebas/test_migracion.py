"""Pruebas de la migración y de reglas de MD 15 [guía B1 T7 grupo 9].

- Una sola cabeza de Alembic (lo exige CI, LT 9.2).
- Comportamiento del único condicional de `peticion_extra` (MD 15).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

RAIZ_BACKEND = Path(__file__).resolve().parent.parent


def test_alembic_tiene_una_sola_cabeza():
    config = Config(str(RAIZ_BACKEND / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    assert len(script.get_heads()) == 1


# --- MD 15: único condicional de peticion_extra ---------------------------------

_COLS = (
    "paciente_id, servicio_id, seccion_id, menu_dieta_id, es_dieta, cantidad, fecha, "
    "entrega_tipo, hora_entrega, franja_id, estado, registrada_por, registrada_en, version"
)


_INSERT = (
    f"INSERT INTO peticion_extra ({_COLS}) VALUES "
    "(1,1,1,1,0,1,'2026-01-15','ahora','2026-01-15 10:00:00',1,:estado,1,"
    "'2026-01-15 10:00:00',1)"
)


@pytest.fixture
def motor_aislado(motor_mysql):
    # Motor propio y desechable: FOREIGN_KEY_CHECKS=0 aísla la prueba del único
    # condicional sin crear todas las dependencias, y al desecharlo no contamina el
    # pool compartido (la variable es por conexión).
    motor = create_engine(motor_mysql.url)
    yield motor
    motor.dispose()


def test_clave_unica_condicional_rechaza_dos_no_canceladas(motor_aislado, esquema_creable):
    with motor_aislado.begin() as con:
        con.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        con.execute(text(_INSERT), {"estado": "registrada"})
    with motor_aislado.connect() as con:
        con.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        with pytest.raises(IntegrityError):
            con.execute(text(_INSERT), {"estado": "registrada"})  # misma clave_unica
            con.commit()


def test_clave_unica_condicional_permite_dos_canceladas(motor_aislado, esquema_creable):
    # Canceladas -> clave_unica NULL -> no chocan (MySQL permite varios NULL).
    with motor_aislado.begin() as con:
        con.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        con.execute(text(_INSERT), {"estado": "cancelada"})
        con.execute(text(_INSERT), {"estado": "cancelada"})
    with motor_aislado.connect() as con:
        total = con.execute(
            text("SELECT COUNT(*) FROM peticion_extra WHERE estado='cancelada'")
        ).scalar_one()
    assert total == 2
