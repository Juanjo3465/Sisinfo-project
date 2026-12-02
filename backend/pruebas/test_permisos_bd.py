"""Pruebas de permisos reales de `sgda_app` en MySQL [LT 9.1], [LT 9.3], [T2/T7].

Verifica que, tras aplicar el esquema de permisos equivalente a
`infra/mysql/post-migracion-permisos.sql`:
- `sgda_app` NO puede hacer UPDATE ni DELETE en `bitacora` (error 1142).
- `sgda_app` SÍ puede hacer INSERT y SELECT en `bitacora`.
- `sgda_app` SÍ puede hacer DELETE en las 4 tablas técnicas (`sesion`,
  `clave_idempotencia`, `trabajo`, `evento_pendiente`) usadas por `logout`,
  idempotencia y `depurar_tecnicas`.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

_TECNICAS = ("sesion", "clave_idempotencia", "trabajo", "evento_pendiente")


def test_permisos_sgda_app_bitacora_y_tablas_tecnicas(motor_mysql, esquema_creable):
    url_root = make_url(str(motor_mysql.url))
    bd = url_root.database
    usuario_test = "sgda_app_perm_test"
    clave_test = "clave_permisos_test_123"

    with motor_mysql.begin() as con:
        con.execute(text(f"DROP USER IF EXISTS '{usuario_test}'@'%'"))
        con.execute(text(f"CREATE USER '{usuario_test}'@'%' IDENTIFIED BY '{clave_test}'"))
        con.execute(text(f"GRANT SELECT, INSERT ON `{bd}`.* TO '{usuario_test}'@'%'"))
        tablas = con.execute(
            text(
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = :bd AND TABLE_TYPE = 'BASE TABLE' "
                "AND TABLE_NAME <> 'bitacora'"
            ),
            {"bd": bd},
        ).scalars()
        for tbl in tablas:
            con.execute(text(f"GRANT UPDATE ON `{bd}`.`{tbl}` TO '{usuario_test}'@'%'"))
        for tbl in _TECNICAS:
            con.execute(text(f"GRANT DELETE ON `{bd}`.`{tbl}` TO '{usuario_test}'@'%'"))
        con.execute(text("FLUSH PRIVILEGES"))

    url_app = url_root.set(username=usuario_test, password=clave_test)
    motor_app = create_engine(url_app, future=True)
    try:
        # Insertar una fila inicial en bitacora como sgda_app debe funcionar.
        with motor_app.begin() as con:
            con.execute(
                text(
                    "INSERT INTO bitacora (en, ip, accion, tabla) "
                    "VALUES (:en, '127.0.0.1', 'probar', 'sesion')"
                ),
                {"en": datetime(2026, 12, 1, 12, 0)},
            )
            total = con.execute(text("SELECT COUNT(*) FROM bitacora")).scalar_one()
            assert total == 1

        # UPDATE y DELETE en bitacora deben estar denegados (MySQL 1142).
        with motor_app.begin() as con, pytest.raises(OperationalError) as exc_upd:
            con.execute(text("UPDATE bitacora SET accion = 'alterar'"))
        assert exc_upd.value.orig.args[0] == 1142

        with motor_app.begin() as con, pytest.raises(OperationalError) as exc_del:
            con.execute(text("DELETE FROM bitacora"))
        assert exc_del.value.orig.args[0] == 1142

        # DELETE en las 4 tablas técnicas debe estar permitido.
        with motor_app.begin() as con:
            for tbl in _TECNICAS:
                con.execute(text(f"DELETE FROM `{tbl}`"))
    finally:
        motor_app.dispose()
        with motor_mysql.begin() as con:
            con.execute(text(f"DROP USER IF EXISTS '{usuario_test}'@'%'"))
            con.execute(text("FLUSH PRIVILEGES"))
