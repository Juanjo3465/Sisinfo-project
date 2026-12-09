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
