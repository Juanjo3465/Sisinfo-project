"""Pruebas de la fábrica de la app y el registro de rutas [LT 5.4], [guía B1 T18]."""

from __future__ import annotations

import importlib

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from sgda import main
from sgda.core.errores import Codigos
from sgda.core.seguridad import usuario_actual

# Rutas que a propósito NO exigen sesión (Nginx y el propio login las protegen).
_PUBLICAS = {
    "/api/v1/salud",
    "/api/v1/salud/vivo",
    "/api/v1/auth/login",
    "/api/v1/auth/recuperar-contrasena",
    "/api/v1/auth/restablecer-contrasena",
}


def _usa_dependencia(dependant, objetivo) -> bool:
    if dependant.call is objetivo:
        return True
    return any(_usa_dependencia(d, objetivo) for d in dependant.dependencies)


def test_importar_no_construye_una_app_global():
    modulo = importlib.import_module("sgda.main")
    assert hasattr(modulo, "crear_app")
    assert not hasattr(modulo, "app")  # no hay app construida al importar


def test_arranca_con_core_auditoria_y_acceso():
    app = main.crear_app()
    paths = {p for p, _ in app.state.rutas_sgda}
    assert {"/api/v1/salud", "/api/v1/salud/vivo", "/api/v1/configuracion"} <= paths
    assert "/api/v1/trabajos/{trabajo_id}" in paths
    assert "/api/v1/auth/me" in paths  # el api.py de acceso se cargó
    # El nivel simple responde sin tocar la base.
    assert TestClient(app).get("/api/v1/salud/vivo").status_code == 200


def test_todas_las_rutas_bajo_el_prefijo():
    app = main.crear_app()
    assert all(p.startswith("/api/v1") for p, _ in app.state.rutas_sgda)
    # Tampoco rutas sueltas fuera de /api/v1 (openapi/docs incluidos).
    for ruta in app.routes:
        path = getattr(ruta, "path", None)
        if isinstance(path, str):
            assert path.startswith("/api/v1")


def test_cada_ruta_tiene_sesion_o_es_publica_explicita():
    # Red de seguridad: si otro paquete agrega una ruta sin `usuario_actual` ni
    # estar en la lista pública, esta prueba falla.
    app = main.crear_app()
    sin_proteccion = [
        path
        for path, ruta in app.state.rutas_sgda
        if not _usa_dependencia(ruta.dependant, usuario_actual) and path not in _PUBLICAS
    ]
    assert sin_proteccion == []


def test_rutas_duplicadas_fallan():
    router = APIRouter()

    @router.get("/x")
    def a():
        return {}

    @router.get("/x")
    def b():
        return {}

    declaradas = main.rutas_declaradas([router])
    with pytest.raises(RuntimeError, match="duplicada"):
        main._verificar_rutas_unicas(declaradas)


def test_import_roto_de_un_modulo_falla_el_arranque(monkeypatch):
    real_find = importlib.util.find_spec
    real_import = importlib.import_module
    roto = "sgda.modulos.cargas.api"

    def find_spec(nombre, *a, **k):
        return object() if nombre == roto else real_find(nombre, *a, **k)

    def import_module(nombre, *a, **k):
        if nombre == roto:
            raise ModuleNotFoundError("import roto de cargas.api")
        return real_import(nombre, *a, **k)

    monkeypatch.setattr(main, "find_spec", find_spec)
    monkeypatch.setattr(main, "import_module", import_module)
    with pytest.raises(ModuleNotFoundError):
        main.crear_app()


def test_error_en_la_app_devuelve_el_formato_con_id_peticion():
    app = main.crear_app()

    @app.get("/api/v1/_boom")
    def boom():
        raise RuntimeError("explotó")

    cli = TestClient(app, raise_server_exceptions=False)
    r = cli.get("/api/v1/_boom", headers={"X-Request-ID": "rid-test"})
    assert r.status_code == 500
    cuerpo = r.json()["error"]
    assert cuerpo["codigo"] == Codigos.ERROR_INTERNO
    assert "rid-test" in cuerpo["mensaje"]  # el id de la petición llega al cuerpo


def test_documentacion_oculta_en_produccion(monkeypatch):
    from sgda.core.config import ajustes

    monkeypatch.setattr(ajustes, "entorno", "produccion")
    monkeypatch.setattr(ajustes, "bd_clave", "secreto-de-prueba")  # para pasar la validación
    monkeypatch.setattr(ajustes, "s3_access_key", "minio-key")
    monkeypatch.setattr(ajustes, "s3_secret_key", "minio-secret")
    app = main.crear_app()
    cli = TestClient(app)
    assert cli.get("/api/v1/docs").status_code == 404
    assert cli.get("/api/v1/openapi.json").status_code == 404


def test_produccion_exige_credenciales_s3(monkeypatch):
    from sgda.core.config import ajustes

    monkeypatch.setattr(ajustes, "entorno", "produccion")
    monkeypatch.setattr(ajustes, "bd_clave", "secreto-de-prueba")
    monkeypatch.setattr(ajustes, "s3_access_key", "")
    monkeypatch.setattr(ajustes, "s3_secret_key", "")
    with pytest.raises(RuntimeError, match="S3"):
        main._validar_config()


# Rutas POST de consulta pura sin efectos (no persisten nada) [guía P2 §2.11].
_POST_SIN_EFECTOS = {
    "/api/v1/incrementos-precio/previsualizar",
    "/api/v1/ajustes/previsualizar",
}


def test_toda_ruta_post_fuera_de_auth_tiene_idempotencia():
    """Red de seguridad [LT 14, Restricción #28]: todo POST de acción fuera de /auth/*
    debe llevar `@con_idempotencia`."""
    app = main.crear_app()
    sin_idempotencia = [
        path
        for path, ruta in app.state.rutas_sgda
        if "POST" in (ruta.methods or set())
        and not path.startswith("/api/v1/auth/")
        and path not in _POST_SIN_EFECTOS
        and not getattr(ruta.endpoint, "_sgda_con_idempotencia", False)
    ]
    assert sin_idempotencia == []


def test_error_sin_cabecera_request_id_no_devuelve_guion():
    app = main.crear_app()

    @app.get("/api/v1/_boom_sin_id")
    def boom_sin_id():
        raise RuntimeError("explotó sin cabecera")

    cli = TestClient(app, raise_server_exceptions=False)
    r = cli.get("/api/v1/_boom_sin_id")
    assert r.status_code == 500
    mensaje = r.json()["error"]["mensaje"]
    assert "Código para soporte: -." not in mensaje
    assert "Código para soporte: " in mensaje
