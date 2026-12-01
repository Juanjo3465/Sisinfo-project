"""Pruebas del módulo `inicio` (`/panel` y `/notificaciones`) [F1 T11]."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.modulos.inicio.api import enrutador, usuario_autenticado
from sgda.modulos.inicio.servicio import (
    limpiar_registros,
    registrar_avisos,
    registrar_resumen,
)


@pytest.fixture(autouse=True)
def _limpiar():
    limpiar_registros()
    yield
    limpiar_registros()


def _crear_cliente(rol_base: str) -> TestClient:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(enrutador, prefix="/api/v1")

    usuario = SimpleNamespace(id=1, rol_base=rol_base, nombre="Prueba")
    app.dependency_overrides[usuario_autenticado] = lambda: usuario
    app.dependency_overrides[sesion_bd] = lambda: None
    return TestClient(app)


def test_panel_combina_bloques_y_aisla_proveedor_que_falla() -> None:
    registrar_resumen(
        "nutricion",
        lambda _db, _u: [
            {
                "id": "programacion.almuerzo_hoy",
                "titulo": "Almuerzo",
                "valor": "3",
                "detalle": "inconsistencias por corregir",
                "tono": "atencion",
                "accion": {
                    "texto": "Ver inconsistencias",
                    "ruta": "/nutricion/programacion",
                },
            }
        ],
    )

    def proveedor_roto(_db, _u):
        raise RuntimeError("fallo simulado")

    registrar_resumen("nutricion", proveedor_roto)

    cliente = _crear_cliente("nutricion")
    res = cliente.get("/api/v1/panel")
    assert res.status_code == 200
    bloques = res.json()["bloques"]
    assert len(bloques) == 2
    assert bloques[0]["id"] == "programacion.almuerzo_hoy"
    assert bloques[1]["tono"] == "error"


def test_notificaciones_etag_304_y_admin_ti_403() -> None:
    instante = datetime(2026, 11, 30, 17, 41, tzinfo=UTC)
    registrar_avisos(
        "contratista",
        lambda _db, _u, _desde: [
            {
                "tipo": "novedad",
                "id": "nov-1",
                "texto": "Cama 405 · Almuerzo · Hiposódica sin confirmar",
                "en": instante,
                "ruta": "/contratista/despacho",
            }
        ],
    )

    cliente_contratista = _crear_cliente("contratista")
    res1 = cliente_contratista.get("/api/v1/notificaciones")
    assert res1.status_code == 200
    assert res1.headers["Cache-Control"] == "no-cache"
    etag = res1.headers["ETag"]
    assert len(res1.json()["elementos"]) == 1

    res_304 = cliente_contratista.get("/api/v1/notificaciones", headers={"If-None-Match": etag})
    assert res_304.status_code == 304

    res_304_lista = cliente_contratista.get(
        "/api/v1/notificaciones", headers={"If-None-Match": f'W/"otro", {etag}'}
    )
    assert res_304_lista.status_code == 304

    cliente_admin = _crear_cliente("admin_ti")
    res_403 = cliente_admin.get("/api/v1/notificaciones")
    assert res_403.status_code == 403
