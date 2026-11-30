from typing import Annotated

from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError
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

    @app.get("/duplicado")
    def _dup():
        raise IntegrityError("INSERT ...", {}, Exception(1062, "Duplicate entry"))

    @app.get("/clave-foranea")
    def _fk():
        raise IntegrityError("INSERT ...", {}, Exception(1452, "FK constraint fails"))

    @app.get("/ocupado")
    def _oc():
        raise OperationalError("SELECT ...", {}, Exception(1205, "Lock wait timeout"))

    @app.get("/deadlock-perdido")
    def _dl():
        raise OperationalError("UPDATE ...", {}, Exception(1213, "Deadlock found"))

    @app.get("/sin-bd")
    def _nobd():
        raise OperationalError("SELECT ...", {}, Exception(2003, "Can't connect"))

    @app.get("/check-violado")
    def _chk():
        raise OperationalError("INSERT ...", {}, Exception(3819, "Check constraint violated"))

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


def test_500_generico_sin_traza_con_id_peticion():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/explota", headers={"X-Request-ID": "rid-500"})
    assert r.status_code == 500
    error = _error(r)
    assert error["codigo"] == Codigos.ERROR_INTERNO
    assert "Código para soporte" in error["mensaje"]
    # Incluye el id de la petición y NUNCA la traza ni el detalle interno.
    assert "rid-500" in error["mensaje"]
    cuerpo = r.text
    assert "Traceback" not in cuerpo
    assert "detalle interno que NO debe filtrarse" not in cuerpo


def test_409_restriccion_unica_desde_integrity_error():
    # Red de seguridad: una violación de unicidad no atrapada da 409, no 500.
    cliente = TestClient(_app())
    r = cliente.get("/duplicado")
    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.YA_EXISTE


def test_integrity_error_no_unico_es_500():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/clave-foranea")
    assert r.status_code == 500
    assert _error(r)["codigo"] == Codigos.ERROR_INTERNO


def test_503_sistema_ocupado_por_lock_wait_timeout():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/ocupado")
    assert r.status_code == 503
    assert _error(r)["codigo"] == Codigos.SISTEMA_OCUPADO


def test_503_sistema_ocupado_por_deadlock_tras_el_reintento():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/deadlock-perdido")
    assert r.status_code == 503
    assert _error(r)["codigo"] == Codigos.SISTEMA_OCUPADO


def test_503_servicio_no_disponible_si_la_bd_no_responde():
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/sin-bd")
    assert r.status_code == 503
    assert _error(r)["codigo"] == Codigos.SERVICIO_NO_DISPONIBLE


def test_operational_error_no_infra_es_500():
    # Un OperationalError con código no-infraestructura (3819 CHECK) es un bug: 500.
    cliente = TestClient(_app(), raise_server_exceptions=False)
    r = cliente.get("/check-violado")
    assert r.status_code == 500
    assert _error(r)["codigo"] == Codigos.ERROR_INTERNO
