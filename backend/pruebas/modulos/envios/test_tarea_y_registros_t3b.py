"""Tarea `revisar_limites_envio`, enriquecedor de P3, liquidación, resumen y bloque de
Inicio [guía P5 T3b], contra MySQL 8. Día 9 dic 2026; límite del almuerzo = inicio de
la siguiente franja normal (S-15)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from sgda.core import tareas
from sgda.core.modelos import EventoPendiente
from sgda.modulos.envios import resumen as resumen_envios  # noqa: F401 - registra el bloque
from sgda.modulos.envios import servicio
from sgda.modulos.envios import tareas as tareas_envios  # noqa: F401 - registra la tarea
from sgda.modulos.inicio import api as inicio_api

from .conftest import CONTRATISTA, DIA, bog
from .test_confirmar_t2a import _individual, _limite_almuerzo, _seccion


def _revisar(e, ahora):
    with e.fabrica() as db:
        n = servicio.revisar_limites_envio(db, ahora)
        db.commit()
    return n


def _eventos(e, nombre: str) -> int:
    with e.fabrica() as db:
        return len(
            db.scalars(select(EventoPendiente).where(EventoPendiente.nombre == nombre)).all()
        )


def test_la_tarea_esta_registrada_con_su_nombre_de_tp04(entorno):
    assert tareas.registrada("revisar_limites_envio") is not None


def test_tarea_publica_una_vez_por_seccion_con_pendientes_al_vencer_el_limite(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])

    n = _revisar(e, _limite_almuerzo(e) + timedelta(minutes=10))

    assert n == 1
    assert _eventos(e, "limite_envio_pasado") == 1


def test_tarea_fuera_de_la_ventana_no_publica_nada(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])

    assert _revisar(e, _limite_almuerzo(e) + timedelta(hours=3)) == 0
    assert _eventos(e, "limite_envio_pasado") == 0


def test_tarea_no_cuenta_lo_que_es_nada_via_oral(entorno):
    e = entorno
    e.programar([("nvo", "programada", e.paciente_id)])

    assert _revisar(e, _limite_almuerzo(e) + timedelta(minutes=10)) == 0


def test_tarea_no_cuenta_lo_ya_enviado(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("dieta", dieta)])).status_code == 201

    assert _revisar(e, _limite_almuerzo(e) + timedelta(minutes=10)) == 0


def test_enriquecedor_devuelve_el_envio_de_cada_dieta_enviada(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)
    r = e.post(CONTRATISTA, _seccion(e))
    assert r.status_code == 201

    with e.fabrica() as db:
        info = servicio.envios_de_dietas(db, [dieta])

    assert info[dieta]["id"] == r.json()["id"]
    assert info[dieta]["tardio"] is False


def test_liquidacion_y_resumen_del_periodo_con_el_envio_de_la_seccion(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.reloj.ahora = bog(12, 30)
    envio_id = e.post(CONTRATISTA, _seccion(e)).json()["id"]

    with e.fabrica() as db:
        liquidacion = servicio.obtener_envio_para_liquidacion(db, envio_id)
        resumen = servicio.resumen_envios_periodo(db, DIA, DIA)

    assert liquidacion["origen"] == "sistema" and len(liquidacion["dietas"]) == 1
    assert resumen["envios"] == 1 and resumen["tardios"] == 0
    assert resumen["porcentaje_tardios"] == 0.0


def test_panel_del_contratista_incluye_el_bloque_de_envios(entorno):
    e = entorno
    e.app.include_router(inicio_api.router)
    cliente, _ = e.cliente(CONTRATISTA)

    r = cliente.get("/panel")

    assert r.status_code == 200, r.text
    assert "envios_hoy" in r.text


def test_f_p5_2_dos_ejecuciones_seguidas_publican_una_sola_vez(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    limite = _limite_almuerzo(e)

    primera = _revisar(e, limite + timedelta(minutes=10))
    segunda = _revisar(e, limite + timedelta(minutes=11))

    assert primera == 1
    assert segunda == 0
    assert _eventos(e, "limite_envio_pasado") == 1


def test_h_p5_8_la_tarea_no_lee_el_reloj_de_ejecucion(entorno, monkeypatch):
    """La tarea decide solo con el `ahora` que recibe. Si leyera el reloj del sistema, esta
    prueba fallaría: el reloj del servicio lanza un error si se llama."""
    from sgda.modulos.envios import servicio as servicio_envios

    def reloj_prohibido():
        raise AssertionError("revisar_limites_envio no debe leer el reloj del sistema")

    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    monkeypatch.setattr(servicio_envios, "ahora_utc", reloj_prohibido)

    assert _revisar(e, _limite_almuerzo(e) + timedelta(minutes=10)) == 1
