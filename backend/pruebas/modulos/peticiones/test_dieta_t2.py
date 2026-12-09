"""Petición de dieta contra P3 real [guía P4 T2], [API 8]: CL-08 a CL-11, S-30, D4.

La lista vigente la pone `entorno.programar_dieta` (tablas de P3); la lectura con
bloqueo y el reemplazo los hace `programacion.servicio` real.
"""

from __future__ import annotations

from sqlalchemy import select

from sgda.core.errores import Codigos
from sgda.modulos.programacion.modelos import DietaProgramada, ObservacionDieta

from .ayudas import bitacora, crear, cuerpo, error, eventos, leer
from .conftest import bog


def pedir_dieta(e, item="BL", confirmar=None, clave="auto", usuario="npardo", **extra):
    datos = cuerpo(e, item=item, **extra)
    if confirmar is not None:
        datos["confirmar"] = confirmar
    return e.post(usuario, datos, clave=clave)


def estados_lista(e, ids: dict) -> tuple[list, list]:
    with e.fabrica() as db:
        dietas = [
            (d.estado, d.reemplazada_por_peticion_id)
            for d in db.scalars(
                select(DietaProgramada)
                .where(DietaProgramada.id.in_(ids["dietas"]))
                .order_by(DietaProgramada.registro)
            )
        ]
        obs = [
            (o.estado, o.cancelada_por_peticion_id)
            for o in db.scalars(
                select(ObservacionDieta).where(ObservacionDieta.id.in_(ids["observaciones"]))
            )
        ]
    return dietas, obs


# --- CL-08 · Ventana de la dieta ---------------------------------------------------------------


def test_cl08_dieta_antes_del_corte_responde_409(entorno):
    entorno.reloj.ahora = bog(11, 29)  # corte del almuerzo 11:30
    r = pedir_dieta(entorno)
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.ANTES_DEL_CORTE


def test_cl08_dieta_fuera_de_ventana_responde_409_con_hora_limite(entorno):
    entorno.reloj.ahora = bog(15, 1)  # fin 13:30 + 90 min
    r = pedir_dieta(entorno)
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.FUERA_DE_VENTANA
    assert "15:00" in error(r)["mensaje"]


def test_dieta_que_no_se_sirve_en_la_franja_responde_400(entorno):
    entorno.reloj.ahora = bog(15, 10)  # Onces: corte 14:30, fin 15:30
    r = pedir_dieta(entorno, item="N", franja="Onces")  # Normal no tiene onces (P2)
    assert r.status_code == 400
    assert "no se sirve en onces" in error(r)["campos"]["menu_dieta_id"]


# --- CL-11 / D4 · Sin efectos se registra directo -----------------------------------------------


def test_cl11_sin_lista_ni_peticiones_se_registra_sin_confirmar(entorno):
    entorno.reloj.ahora = bog(12, 30)
    r = pedir_dieta(entorno)
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["es_dieta"], p["cantidad"], p["franja"]["nombre"]) == (True, 1, "Almuerzo")
    assert p["novedad_creada"] is False
    assert eventos(entorno, "peticion_registrada")[-1]["cambio_dieta_enviada"] is False


# --- CL-09 · 409 requiere_confirmacion → confirmar -----------------------------------------------


def _escenario_completo(e):
    """Lista con Normal + adicional programado y una petición de yogur en el almuerzo."""
    yogur = crear(e, item="YOG")  # 09:00, antes de que empiece el almuerzo
    ids = e.programar_dieta([("N", "programada")], observaciones=[("GEL", "programada")])
    e.reloj.ahora = bog(12, 30)
    return yogur, ids


def test_cl09_requiere_confirmacion_con_efectos_unificados(entorno):
    yogur, ids = _escenario_completo(entorno)
    r = pedir_dieta(entorno)
    assert r.status_code == 409
    cuerpo_error = error(r)
    assert cuerpo_error["codigo"] == Codigos.REQUIERE_CONFIRMACION
    assert cuerpo_error["efectos"] == {
        "dietas_reemplazadas": [{"id": ids["dietas"][0], "dieta": "Normal", "registro": 1}],
        "observaciones_canceladas": [
            {"id": ids["observaciones"][0], "producto": "Gelatina sin azúcar"}
        ],
        "peticiones_canceladas": [{"id": yogur["id"], "producto": yogur["producto"]["nombre"]}],
        "dieta_ya_enviada": False,
    }
    # El 409 no deja nada escrito.
    assert estados_lista(entorno, ids) == ([("programada", None)], [("programada", None)])
    assert leer(entorno, yogur["id"]).estado == "registrada"


def test_cl09_confirmar_reemplaza_la_lista_y_cancela_lo_demas(entorno):
    yogur, ids = _escenario_completo(entorno)
    r = pedir_dieta(entorno, confirmar=True)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert estados_lista(entorno, ids) == ([("reemplazada", pid)], [("cancelada", pid)])
    cancelada = leer(entorno, yogur["id"])
    assert (cancelada.estado, cancelada.motivo_cancelacion) == ("cancelada", "cambio_de_dieta")
    assert [b.accion for b in bitacora(entorno, yogur["id"])] == ["crear", "cancelar"]
    assert eventos(entorno, "peticion_cancelada")[-1]["peticion_id"] == yogur["id"]
    registrada = eventos(entorno, "peticion_registrada")[-1]
    assert (registrada["peticion_id"], registrada["es_dieta"]) == (pid, True)
    assert registrada["cambio_dieta_enviada"] is False


def test_s30_paciente_con_dos_registros_reemplaza_ambos(entorno):
    ids = entorno.programar_dieta([("N", "programada"), ("BL", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    r = pedir_dieta(entorno, item="S/S")
    assert r.status_code == 409
    reemplazadas = error(r)["efectos"]["dietas_reemplazadas"]
    assert [(d["registro"], d["dieta"]) for d in reemplazadas] == [(1, "Normal"), (2, "Blanda")]
    r = pedir_dieta(entorno, item="S/S", confirmar=True)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert estados_lista(entorno, ids)[0] == [("reemplazada", pid), ("reemplazada", pid)]


def test_dieta_ya_enviada_exige_justificacion(entorno):
    ids = entorno.programar_dieta([("N", "enviada")])
    entorno.reloj.ahora = bog(12, 30)
    r = pedir_dieta(entorno)
    assert r.status_code == 409
    assert error(r)["efectos"]["dieta_ya_enviada"] is True
    r = pedir_dieta(entorno, confirmar=True)
    assert r.status_code == 400
    assert "justificacion" in error(r)["campos"]
    r = pedir_dieta(entorno, confirmar=True, justificacion="  ")
    assert r.status_code == 400
    r = pedir_dieta(entorno, confirmar=True, justificacion="Cambio ordenado por el médico")
    assert r.status_code == 201, r.text
    assert r.json()["justificacion"] == "Cambio ordenado por el médico"
    assert estados_lista(entorno, ids)[0] == [("reemplazada", r.json()["id"])]
    assert eventos(entorno, "peticion_registrada")[-1]["cambio_dieta_enviada"] is True


def test_dieta_no_elaborada_no_cuenta_como_enviada(entorno):
    entorno.programar_dieta([("N", "no_elaborada")])
    entorno.reloj.ahora = bog(12, 30)
    r = pedir_dieta(entorno)
    assert r.status_code == 409
    assert error(r)["efectos"]["dieta_ya_enviada"] is False
    assert pedir_dieta(entorno, confirmar=True).status_code == 201


def test_lista_ya_reemplazada_o_cancelada_no_tiene_efectos(entorno):
    entorno.programar_dieta([("N", "cancelada")])
    entorno.reloj.ahora = bog(12, 30)
    assert pedir_dieta(entorno).status_code == 201  # D4: sin efectos, directo


# --- cambio_dieta_repetido --------------------------------------------------------------------


def test_segundo_cambio_de_dieta_responde_409_cambio_dieta_repetido(entorno):
    entorno.programar_dieta([("N", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    assert pedir_dieta(entorno, confirmar=True).status_code == 201
    for confirmar in (None, True):
        r = pedir_dieta(entorno, item="S/S", confirmar=confirmar, usuario="dsuarez")
        assert r.status_code == 409
        assert error(r)["codigo"] == Codigos.CAMBIO_DIETA_REPETIDO


# --- CL-10 · Carrera entre el 409 y la confirmación ---------------------------------------------


def test_cl10_la_dieta_se_envio_entre_el_409_y_la_confirmacion(entorno):
    ids = entorno.programar_dieta([("N", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    assert pedir_dieta(entorno).status_code == 409
    with entorno.fabrica() as db:  # la cocina la envía mientras el usuario confirma
        db.get(DietaProgramada, ids["dietas"][0]).estado = "enviada"
        db.commit()
    r = pedir_dieta(entorno, confirmar=True)
    assert r.status_code == 400
    assert "justificacion" in error(r)["campos"]


def test_cl10_otro_gano_el_cambio_de_dieta_antes_de_confirmar(entorno):
    entorno.programar_dieta([("N", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    assert pedir_dieta(entorno).status_code == 409
    assert pedir_dieta(entorno, item="S/S", confirmar=True, usuario="dsuarez").status_code == 201
    r = pedir_dieta(entorno, confirmar=True)
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.CAMBIO_DIETA_REPETIDO


def test_cl10_la_clave_del_409_se_reusa_al_confirmar(entorno):
    entorno.programar_dieta([("N", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    sesion = entorno.cliente("npardo")
    clave = "clave-dieta-confirmar-01"
    r = entorno.post(sesion, cuerpo(entorno, item="BL"), clave=clave)
    assert error(r)["codigo"] == Codigos.REQUIERE_CONFIRMACION
    r = entorno.post(sesion, {**cuerpo(entorno, item="BL"), "confirmar": True}, clave=clave)
    assert r.status_code == 201, r.text
