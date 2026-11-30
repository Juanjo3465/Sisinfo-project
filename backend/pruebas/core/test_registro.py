import io
import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.registro import FiltroSensibles, FormateadorJson, MiddlewareRegistro


def _app_con_captura():
    app = FastAPI()
    app.add_middleware(MiddlewareRegistro)

    @app.get("/saludo")
    def saludo():
        return {"ok": True}

    buffer = io.StringIO()
    manejador = logging.StreamHandler(buffer)
    manejador.setFormatter(FormateadorJson())
    manejador.addFilter(FiltroSensibles())
    raiz = logging.getLogger()
    raiz.addHandler(manejador)
    raiz.setLevel(logging.INFO)
    return app, buffer, manejador


def test_registro_incluye_id_peticion_y_no_la_cookie():
    app, buffer, manejador = _app_con_captura()
    try:
        cliente = TestClient(app)
        respuesta = cliente.get(
            "/saludo",
            headers={"X-Request-ID": "rid-123", "Cookie": "sgda_sesion=SECRETO_COOKIE"},
        )
        assert respuesta.status_code == 200
        assert respuesta.headers["x-request-id"] == "rid-123"
    finally:
        logging.getLogger().removeHandler(manejador)

    salida = buffer.getvalue()
    assert "SECRETO_COOKIE" not in salida
    lineas = [json.loads(linea) for linea in salida.splitlines() if linea.strip()]
    assert any(registro.get("id_peticion") == "rid-123" for registro in lineas)


def test_genera_id_peticion_si_no_viene_de_nginx():
    app, buffer, manejador = _app_con_captura()
    try:
        cliente = TestClient(app)
        respuesta = cliente.get("/saludo")
        assert respuesta.status_code == 200
        assert respuesta.headers.get("x-request-id")
    finally:
        logging.getLogger().removeHandler(manejador)
