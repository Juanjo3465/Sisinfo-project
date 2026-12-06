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


def _limpiar_datos(motor, tablas):
    """Deja las tablas vacías sin tocar la estructura (rápido, para reusar el
    esquema entre pruebas). Se usa `DELETE`, no `TRUNCATE`: en InnoDB `TRUNCATE`
    recrea el tablespace de cada tabla (lento, ~tan caro como recrear el esquema),
    mientras que `DELETE` sobre una tabla vacía —el caso normal entre pruebas— es
    casi instantáneo. No se reinicia el AUTO_INCREMENT: ninguna prueba depende de
    ids concretos (los capturan tras el flush o usan objetos propios).

    `FOREIGN_KEY_CHECKS=0` permite borrar sin orden topológico y se restaura a 1
    en la **misma** conexión antes de devolverla al pool (la variable es por
    conexión: si se dejara en 0, contaminaría pruebas posteriores)."""
    with motor.begin() as con:
        con.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for nombre in tablas:
            con.execute(text(f"DELETE FROM `{nombre}`"))
        con.execute(text("SET FOREIGN_KEY_CHECKS=1"))


@pytest.fixture(scope="session")
def _esquema_sesion(motor_mysql):
    """Crea el esquema creable **una sola vez por sesión** y lo borra al final.
    Antes se recreaba en cada prueba (drop_all + create_all de 70 tablas), lo que
    volvía la suite muy lenta [deuda de rendimiento de pruebas]."""
    nombres = crear_esquema_creable(motor_mysql)
    yield nombres
    borrar_esquema_creable(motor_mysql)


@pytest.fixture
def esquema_creable(motor_mysql, _esquema_sesion):
    """Esquema creable listo y **vacío** para la prueba. Reusa el esquema de la
    sesión y solo limpia los datos (no recrea tablas). Devuelve el conjunto de
    nombres, igual que antes, para no cambiar el contrato de las pruebas.

    Si otra prueba vació la base por completo (p. ej. la de la migración Alembic),
    el esquema se vuelve a crear de forma perezosa."""
    faltan = set(_esquema_sesion) - set(_nombres_tablas_en_bd(motor_mysql))
    if faltan:
        crear_esquema_creable(motor_mysql)
    else:
        _limpiar_datos(motor_mysql, _esquema_sesion)
    return _esquema_sesion


def _nombres_tablas_en_bd(motor) -> set[str]:
    """Tablas que existen ahora mismo en la base de pruebas."""
    with motor.connect() as con:
        filas = con.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE()")
        )
        return {fila[0] for fila in filas}


def vaciar_base(motor) -> None:
    """Elimina **todas** las tablas de la base de pruebas (incluida
    `alembic_version`). La usa la prueba de la migración para partir de una base
    vacía y para dejarla limpia al terminar."""
    with motor.begin() as con:
        con.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for nombre in _nombres_tablas_en_bd(motor):
            con.execute(text(f"DROP TABLE IF EXISTS `{nombre}`"))
        con.execute(text("SET FOREIGN_KEY_CHECKS=1"))


@pytest.fixture
def sesion_de(fabrica_sesion_pruebas):
    """Crea una sesión directa en BD para `usuario` (código o modelo), coloca las
    cookies `sgda_sesion` y `sgda_csrf` en `cliente` y devuelve el token CSRF [guía B1 §6]."""
    import secrets
    from datetime import timedelta

    from sqlalchemy import select

    from sgda.core.seguridad import hash_token
    from sgda.core.tiempo import ahora_utc
    from sgda.modulos.acceso.modelos import Sesion, Usuario

    def _crear(cliente, usuario) -> str:
        token_plano = secrets.token_urlsafe(32)
        csrf_plano = secrets.token_urlsafe(32)
        ahora = ahora_utc().replace(tzinfo=None)
        with fabrica_sesion_pruebas() as db:
            if isinstance(usuario, str):
                u = db.execute(select(Usuario).where(Usuario.usuario == usuario)).scalar_one()
                uid = u.id
            elif isinstance(usuario, int):
                uid = usuario
            else:
                uid = usuario.id
            db.add(
                Sesion(
                    token_hash=hash_token(token_plano),
                    csrf_hash=hash_token(csrf_plano),
                    usuario_id=uid,
                    creada_en=ahora,
                    ultima_actividad_en=ahora,
                    vence_en=ahora + timedelta(hours=8),
                    ip="127.0.0.1",
                )
            )
            db.commit()
        cliente.cookies.set("sgda_sesion", token_plano)
        cliente.cookies.set("sgda_csrf", csrf_plano)
        return csrf_plano

    return _crear
