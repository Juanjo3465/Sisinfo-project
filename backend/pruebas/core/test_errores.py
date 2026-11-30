from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.orm.exc import StaleDataError

from sgda.core.errores import (
    Codigos,
    Conflicto,
    NoEncontrado,
    RangoInvalido,
    SinPermiso,
    SinSesion,
    registrar_manejadores_error,
)


class _Cuerpo(BaseModel):
    cantidad: int


class _Filtros(BaseModel):
    model_config = {"extra": "forbid"}
    q: str | None = None


def _app() -> FastAPI:
    app = FastAPI()
    registrar_manejadores_error(app)

    @app.post("/body")
    def _body(cuerpo: _Cuerpo):  # pragma: no cover - se valida antes de entrar
        return {"ok": cuerpo.cantidad}

    @app.get("/lista")
    def _lista(filtros: Annotated[_Filtros, Query()]):  # pragma: no cover
        return {"ok": True}

    @app.get("/sin-permiso")
    def _sp():
        raise SinPermiso()

    @app.get("/no-encontrado")
    def _ne():
        raise NoEncontrado()

    @app.get("/sin-sesion")
    def _ss():
        raise SinSesion()

    @app.get("/conflicto")
    def _co():
        raise Conflicto("El periodo ya fue aprobado.", Codigos.PERIODO_APROBADO)

    @app.get("/rango")
    def _ra():
        raise RangoInvalido()

    @app.get("/stale")
    def _st():
        raise StaleDataError("version cambió")

    @app.get("/explota")
    def _ex():
        raise ValueError("detalle interno que NO debe filtrarse")

    return app


def _error(respuesta):
    return respuesta.json()["error"]


def test_400_datos_invalidos_por_campo():
    cliente = TestClient(_app())
    r = cliente.post("/body", json={"cantidad": "no-numero"})
    assert r.status_code == 400
    error = _error(r)
    assert error["codigo"] == Codigos.DATOS_INVALIDOS
    assert "cantidad" in error["campos"]


def test_400_filtro_no_permitido():
    cliente = TestClient(_app())
    r = cliente.get("/lista", params={"desconocido": "1"})
    assert r.status_code == 400
    error = _error(r)
    assert error["codigo"] == Codigos.FILTRO_NO_PERMITIDO
    assert "desconocido" in error["campos"]


def test_403_sin_permiso():
    cliente = TestClient(_app())
    r = cliente.get("/sin-permiso")
    assert r.status_code == 403
    assert _error(r)["codigo"] == Codigos.SIN_PERMISO


def test_404_no_encontrado():
    cliente = TestClient(_app())
    r = cliente.get("/no-encontrado")
    assert r.status_code == 404
    assert _error(r)["codigo"] == Codigos.NO_ENCONTRADO


def test_401_sin_sesion():
    cliente = TestClient(_app())
    r = cliente.get("/sin-sesion")
    assert r.status_code == 401
    assert _error(r)["codigo"] == Codigos.SIN_SESION


def test_409_conflicto_con_su_codigo():
    cliente = TestClient(_app())
    r = cliente.get("/conflicto")
    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.PERIODO_APROBADO


def test_400_rango_invalido():
    cliente = TestClient(_app())
    r = cliente.get("/rango")
    assert r.status_code == 400
    assert _error(r)["codigo"] == Codigos.RANGO_INVALIDO


def test_409_cambio_concurrente_desde_stale_data_error():
    cliente = TestClient(_app())
    r = cliente.get("/stale")
    assert r.status_code == 409
    error = _error(r)
    assert error["codigo"] == Codigos.CAMBIO_CONCURRENTE
    assert "recarga" in error["mensaje"].lower()


def test_500_generico_sin_traza_con_codigo_de_soporte():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/explota")
    assert r.status_code == 500
    error = _error(r)
    assert error["codigo"] == Codigos.ERROR_INTERNO
    assert "Código para soporte" in error["mensaje"]
    # Nunca la traza ni el detalle interno.
    cuerpo = r.text
    assert "Traceback" not in cuerpo
    assert "detalle interno que NO debe filtrarse" not in cuerpo
