"""`GET /envios` y `GET /envios/{id}` contra MySQL 8 [guía P5 T3a].

Contratista (`jrios.ext`) y Hotelería (`lmartinez`) consultan; enfermería no."""

from __future__ import annotations

from sgda.core.errores import Codigos
from sgda.modulos.envios.modelos import Envio  # noqa: F401 - referencia del modelo

from .conftest import CONTRATISTA, ENFERMERIA, bog
from .test_confirmar_t2a import _individual, _seccion

HOTELERIA = "lmartinez"


def _listar(e, usuario: str, query: str = ""):
    cliente, _ = e.cliente(usuario)
    return cliente.get(f"/envios{query}")


def _error(r) -> dict:
    return r.json()["error"]


def _envio_seccion(e) -> int:
    e.reloj.ahora = bog(12, 30)
    r = e.post(CONTRATISTA, _seccion(e))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_contratista_y_hoteleria_ven_el_historial_con_quien_y_cuando(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    envio_id = _envio_seccion(e)

    for usuario in (CONTRATISTA, HOTELERIA):
        r = _listar(e, usuario)
        assert r.status_code == 200, r.text
        cuerpo = r.json()
        assert cuerpo["total"] == 1 and cuerpo["elementos"][0]["id"] == envio_id
        assert cuerpo["elementos"][0]["franja"]["nombre"] == "Almuerzo"
        assert cuerpo["elementos"][0]["seccion"]["codigo"] == "12S"
        assert cuerpo["elementos"][0]["confirmado_por"]["nombre"] == "Julián Ríos"
        assert cuerpo["elementos"][0]["confirmado_en"].endswith("Z")


def test_filtros_modo_y_tardio_de_la_lista_blanca(entorno):
    e = entorno
    primera, segunda = e.programar(
        [
            ("dieta", "programada", e.paciente_id),
            ("dieta", "programada", e.paciente_sin_prioridad_id),
        ]
    )["dietas"]
    e.reloj.ahora = bog(12, 40)
    assert e.post(CONTRATISTA, _individual(e, [("dieta", primera)])).status_code == 201
    _envio_seccion(e)  # envía lo que queda (la segunda dieta)

    individuales = _listar(e, CONTRATISTA, "?modo=individual").json()
    tardios = _listar(e, CONTRATISTA, "?tardio=true").json()

    assert [x["modo"] for x in individuales["elementos"]] == ["individual"]
    assert tardios["total"] == 0


def test_filtro_desconocido_responde_400(entorno):
    e = entorno
    r = _listar(e, CONTRATISTA, "?estado=enviada")
    assert r.status_code == 400
    assert _error(r)["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_rango_de_fechas_invertido_responde_400(entorno):
    e = entorno
    r = _listar(e, CONTRATISTA, "?desde=2026-12-10&hasta=2026-12-09")
    assert r.status_code == 400


def test_detalle_lista_los_elementos_y_quien_y_cuando(entorno):
    e = entorno
    (dieta,) = e.programar(
        [("dieta", "programada", e.paciente_id)], observaciones=[("GEL", "programada")]
    )["dietas"]
    envio_id = _envio_seccion(e)

    cliente, _ = e.cliente(HOTELERIA)
    r = cliente.get(f"/envios/{envio_id}")

    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["elementos"]["dietas"] == [dieta]
    assert len(cuerpo["elementos"]["observaciones"]) == 1
    assert cuerpo["confirmado_por"]["nombre"] == "Julián Ríos"
    assert cuerpo["origen"] == "sistema" and cuerpo["tardio"] is False
    assert cuerpo["fila_carga_id"] is None


def test_detalle_inexistente_responde_404(entorno):
    e = entorno
    cliente, _ = e.cliente(HOTELERIA)
    assert cliente.get("/envios/999999").status_code == 404


def test_enfermeria_no_puede_consultar_envios(entorno):
    e = entorno
    assert _listar(e, ENFERMERIA).status_code == 403
