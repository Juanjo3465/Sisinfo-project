"""Pruebas del módulo `inicio` (`/panel` y `/notificaciones`) [F1 T11]."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import usuario_actual
from sgda.modulos.inicio import servicio as inicio_servicio
from sgda.modulos.inicio.api import router
from sgda.modulos.inicio.servicio import (
    limpiar_registros,
    registrar_avisos,
    registrar_resumen,
)


@pytest.fixture(autouse=True)
def _limpiar():
    resumen_previo = {k: list(v) for k, v in inicio_servicio._proveedores_resumen.items()}
    avisos_previos = {k: list(v) for k, v in inicio_servicio._proveedores_avisos.items()}
    limpiar_registros()
    try:
        yield
    finally:
        limpiar_registros()
        for rol, fns in resumen_previo.items():
            for fn in fns:
                registrar_resumen(rol, fn)
        for rol, fns in avisos_previos.items():
            for fn in fns:
                registrar_avisos(rol, fn)


def _crear_cliente(rol_base: str | None, rol: str | None = None) -> TestClient:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    usuario = SimpleNamespace(id=1, rol=rol or rol_base, rol_base=rol_base, nombre="Prueba")
    app.dependency_overrides[usuario_actual] = lambda: usuario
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

    cliente_admin_sin_base = _crear_cliente(None, rol="admin_ti")
    res_403_sin_base = cliente_admin_sin_base.get("/api/v1/notificaciones")
    assert res_403_sin_base.status_code == 403


def test_crear_app_monta_rutas_inicio_y_acepta_sin_rol_base() -> None:
    from sgda.main import crear_app

    registrar_resumen(
        "nutricion",
        lambda _db, _u: [
            {
                "id": "programacion.hoy",
                "titulo": "Hoy",
                "valor": "1",
                "detalle": "ok",
                "tono": "neutro",
            }
        ],
    )
    app = crear_app()
    usuario = SimpleNamespace(id=2, rol="nutricion", rol_base=None, nombre="Natalia")
    app.dependency_overrides[usuario_actual] = lambda: usuario
    app.dependency_overrides[sesion_bd] = lambda: None

    cliente = TestClient(app)
    res = cliente.get("/api/v1/panel")
    assert res.status_code == 200
    assert res.json()["bloques"][0]["id"] == "programacion.hoy"


def test_notificaciones_normaliza_naive_y_aisla_fallo_de_proveedor() -> None:
    from datetime import UTC, datetime

    from sgda.modulos.inicio.servicio import obtener_notificaciones, registrar_avisos

    def proveedor_roto(_db, _usuario, _desde):
        raise RuntimeError("fallo simulado")

    def proveedor_naive(_db, _usuario, _desde):
        return [
            {
                "id": "aviso-naive",
                "tipo": "carga",
                "texto": "Carga lista",
                "ruta": "/nutricion/programacion",
                "en": datetime(2026, 12, 1, 15, 0, 0),  # naive -> UTC
            },
            {
                "id": "aviso-aware",
                "tipo": "carga",
                "texto": "Carga más reciente",
                "ruta": "/nutricion/programacion",
                "en": datetime(2026, 12, 1, 16, 0, 0, tzinfo=UTC),
            },
        ]

    registrar_avisos("nutricion", proveedor_roto)
    registrar_avisos("nutricion", proveedor_naive)

    usuario = SimpleNamespace(id=2, rol="nutricion", rol_base=None, nombre="Natalia")
    resp, etag = obtener_notificaciones(None, usuario, desde=datetime(2026, 12, 1, 12, 0, 0))
    assert etag.startswith('W/"')
    assert [e.id for e in resp.elementos] == ["aviso-aware", "aviso-naive"]
    assert resp.marca.tzinfo is not None
    # H-7: el fallo del proveedor no se traga en silencio; el feed queda marcado incompleto.
    assert resp.incompleto is True
