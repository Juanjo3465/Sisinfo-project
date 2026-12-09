"""H-b (T5): el 409 `ya_enviado` de una petición dice quién la envió y a qué hora [API 9].

Contra MySQL 8: P5 registra su descriptor en P4 al importar sus manejadores."""

from __future__ import annotations

from sgda.modulos.envios import servicio

from .conftest import CONTRATISTA, ENFERMERIA, bog
from .test_confirmar_t2a import _individual, _peticion_almuerzo


def _cancelar(e, usuario: str, peticion_id: int):
    cliente, csrf = e.cliente(usuario)
    return cliente.post(
        f"/peticiones-extra/{peticion_id}/cancelar",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": f"hb-{usuario}-{peticion_id}"},
    )


def test_hb_cancelar_peticion_enviada_dice_quien_y_a_que_hora(entorno):
    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("peticion", peticion)])).status_code == 201

    r = _cancelar(e, ENFERMERIA, peticion)

    assert r.status_code == 409
    error = r.json()["error"]
    assert error["codigo"] == "ya_enviado"
    assert "Julián Ríos" in error["mensaje"]
    assert "12:30" in error["mensaje"]


def test_hb_describir_envio_es_none_mientras_la_peticion_esta_pendiente(entorno):
    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    with e.fabrica() as db:
        assert servicio.describir_envio(db, "peticion", peticion) is None
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("peticion", peticion)])).status_code == 201
    with e.fabrica() as db:
        texto = servicio.describir_envio(db, "peticion", peticion)
    assert texto is not None and "Esta petición ya fue enviada por Julián Ríos" in texto


# --- H-P5-1: los otros tres caminos del 409 de H-b ---------------------------------------


def test_hb_modificar_peticion_enviada_dice_quien_y_a_que_hora(entorno):
    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("peticion", peticion)])).status_code == 201

    cliente, csrf = e.cliente(ENFERMERIA)
    r = cliente.patch(
        f"/peticiones-extra/{peticion}",
        json={"version": 1, "cantidad": 2},
        headers={"X-CSRF-Token": csrf},
    )

    assert r.status_code == 409
    error = r.json()["error"]
    assert error["codigo"] == "ya_enviado"
    assert "Julián Ríos" in error["mensaje"] and "12:30" in error["mensaje"]


def test_hb_cancelar_por_novedad_una_peticion_enviada_dice_quien_y_a_que_hora(entorno):
    from types import SimpleNamespace

    from sgda.core.errores import Codigos, Conflicto
    from sgda.modulos.peticiones import servicio as peticiones

    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("peticion", peticion)])).status_code == 201

    with e.fabrica() as db:
        try:
            peticiones.cancelar_por_novedad(db, peticion, SimpleNamespace(id=1), bog(13, 0))
        except Conflicto as error:
            assert error.codigo == Codigos.YA_ENVIADO
            assert "Julián Ríos" in error.mensaje and "12:30" in error.mensaje
        else:
            raise AssertionError("cancelar_por_novedad debió responder 409 ya_enviado")


def test_hb_dieta_enviada_no_llega_a_ya_enviado_porque_la_version_ya_es_definitiva(entorno):
    """H-b para dietas: `cancelar_dieta` comprueba primero el corte (y la versión vigente).
    Una dieta enviada siempre está en una versión definitiva, así que responde
    `edicion_vencida` y nunca `ya_enviado`. Por eso el mensaje de H-b no aplica aquí."""
    from sgda.modulos.programacion import api as programacion_api

    e = entorno
    e.app.include_router(programacion_api.router)
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("dieta", dieta)])).status_code == 201

    cliente, csrf = e.cliente("npardo")
    r = cliente.post(
        f"/dietas-programadas/{dieta}/cancelar",
        json={"motivo": "Prueba de H-b"},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": f"hb-dieta-{dieta}"},
    )

    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "edicion_vencida"
