"""Pruebas de GET /salud [API 2], [LT 8.4], [guía B1 T16]."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from sgda.core import salud
from sgda.core.tiempo import ahora_utc

# Campos seguros que puede traer /salud (nunca texto de excepciones ni versiones).
_CAMPOS = {
    "estado",
    "base",
    "almacenamiento",
    "latido_s",
    "trabajos_pendientes",
    "mas_viejo_s",
    "trabajos_fallidos",
}


@pytest.fixture
def cliente(monkeypatch, fabrica_sesion_pruebas, esquema_creable, motor_mysql):
    monkeypatch.setattr(salud, "_chequeo_almacenamiento", None)
    monkeypatch.setattr(salud, "_motor_salud", lambda: motor_mysql)
    app = FastAPI()
    app.include_router(salud.router)
    return TestClient(app, raise_server_exceptions=False), fabrica_sesion_pruebas, monkeypatch


def _latido(fabrica, hace_segundos: int) -> None:
    cuando = ahora_utc().replace(tzinfo=None) - timedelta(seconds=hace_segundos)
    with fabrica() as db:
        db.execute(
            text(
                "INSERT INTO latido_trabajador (trabajador, ultimo_latido_en, version_codigo) "
                "VALUES ('w', :t, 'dev')"
            ),
            {"t": cuando},
        )
        db.commit()


def test_vivo_siempre_200(cliente):
    cli, *_ = cliente
    r = cli.get("/salud/vivo")
    assert r.status_code == 200 and r.json() == {"estado": "vivo"}


def test_todo_bien_200_con_los_campos(cliente):
    cli, fabrica, _ = cliente
    _latido(fabrica, hace_segundos=3)
    r = cli.get("/salud")
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) == _CAMPOS  # solo códigos y conteos, nada más
    assert cuerpo["base"] == "ok"
    assert cuerpo["estado"] == "listo"


def test_sin_latido_da_503(cliente):
    cli, *_ = cliente  # no se inserta latido (arranque en frío)
    r = cli.get("/salud")
    assert r.status_code == 503
    assert r.json()["latido_s"] is None


def test_latido_viejo_da_503(cliente):
    cli, fabrica, _ = cliente
    _latido(fabrica, hace_segundos=61)
    r = cli.get("/salud")
    assert r.status_code == 503
    assert r.json()["latido_s"] >= 60


def test_almacenamiento_caido_da_503(cliente):
    cli, fabrica, monkeypatch = cliente
    _latido(fabrica, hace_segundos=3)
    monkeypatch.setattr(salud, "_chequeo_almacenamiento", lambda: False)
    r = cli.get("/salud")
    assert r.status_code == 503
    assert r.json()["almacenamiento"] == "error"


def test_trabajos_fallidos_se_reflejan_sin_tumbar_salud(cliente):
    cli, fabrica, _ = cliente
    _latido(fabrica, hace_segundos=3)
    ahora = ahora_utc().replace(tzinfo=None)
    with fabrica() as db:
        db.execute(
            text(
                "INSERT INTO trabajo (tipo, estado, intentos, max_intentos, disponible_desde, "
                "creado_en, terminado_en) VALUES ('t','fallido',5,5,:t,:t,:t)"
            ),
            {"t": ahora},
        )
        db.commit()
    r = cli.get("/salud")
    assert r.status_code == 200  # un fallido no tumba /salud
    assert r.json()["trabajos_fallidos"] == 1


def test_base_caida_da_503_sin_fuga(cliente):
    cli, _, monkeypatch = cliente
    malo = create_engine(
        "mysql+pymysql://root:x@127.0.0.1:1/nada", connect_args={"connect_timeout": 1}
    )
    monkeypatch.setattr(salud, "_motor_salud", lambda: malo)
    r = cli.get("/salud")
    assert r.status_code == 503
    cuerpo = r.json()
    assert cuerpo["base"] == "error"
    assert set(cuerpo) == _CAMPOS  # no se filtra el texto del error de conexión
    malo.dispose()
