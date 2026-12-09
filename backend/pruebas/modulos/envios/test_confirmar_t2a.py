"""`POST /envios` contra MySQL 8 [guía P5 T2a: CL-01, CL-02, CL-03, CL-06, CL-07, CL-08, CL-09].

Día 9 dic 2026, Almuerzo (franja normal). Usuarios sintéticos: `jrios.ext` contratista,
`dsuarez` enfermería (sin permiso para confirmar)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos
from sgda.core.modelos import EventoPendiente
from sgda.modulos.auditoria.modelos import Bitacora

from .conftest import CONTRATISTA, DIA, ENFERMERIA, bog


def _seccion(e, **extra) -> dict:
    return {
        "modo": "seccion",
        "fecha": DIA.isoformat(),
        "franja_id": e.franjas["Almuerzo"],
        "seccion_id": e.seccion_id,
        **extra,
    }


def _individual(e, elementos: list[tuple[str, int]], franja: str = "Almuerzo", fecha=None) -> dict:
    return {
        "modo": "individual",
        "fecha": (fecha or DIA).isoformat(),
        "franja_id": e.franjas[franja],
        "elementos": [{"clase": c, "id": i} for c, i in elementos],
    }


def _error(r) -> dict:
    return r.json()["error"]


def _peticion_almuerzo(e, paciente_id: int) -> int:
    r = e.peticion(
        ENFERMERIA,
        {
            "paciente_id": paciente_id,
            "menu_dieta_id": e.items["GEL"],
            "cantidad": 1,
            "entrega_tipo": "franja",
            "franja_id": e.franjas["Almuerzo"],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _limite_almuerzo(e):
    """Inicio de la siguiente franja normal después del almuerzo (límite de envío, S-15)."""
    normales = sorted(
        (f for f in e.franjas_info.values() if f.tipo == "normal"), key=lambda f: f.inicio
    )
    almuerzo = e.franjas_info["Almuerzo"]
    return next(f for f in normales if f.inicio > almuerzo.inicio).inicio


# --- CL-01: envío por sección ---------------------------------------------------------


def test_cl01_envio_por_seccion_confirma_lo_pendiente_y_excluye_nada_via_oral(entorno):
    e = entorno
    nvo, normal = e.programar(
        [
            ("nvo", "programada", e.paciente_sin_prioridad_id),
            ("dieta", "programada", e.paciente_id),
        ],
        observaciones=[("GEL", "programada")],
    )["dietas"]
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(12, 30)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["modo"] == "seccion"
    assert cuerpo["elementos"] == {"dietas": 1, "observaciones": 1, "peticiones": 1}
    assert cuerpo["tardio"] is False
    assert cuerpo["seccion"]["codigo"] == "12S"
    assert cuerpo["confirmado_por"]["nombre"] == "Julián Ríos"
    # La dieta «Nada vía oral» sigue pendiente (S-33); su observación sí se envió.
    assert e.dieta_estado(nvo) == ("programada", None)
    assert e.dieta_estado(normal)[0] == "enviada"
    envios = e.envios()
    assert len(envios) == 1 and envios[0].origen == "sistema"
    assert peticion and envios[0].elementos == 3


def test_cl01_segundo_envio_de_la_seccion_responde_ya_enviado_con_quien_y_hora(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _seccion(e)).status_code == 201

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    error = _error(r)
    assert error["codigo"] == Codigos.YA_ENVIADO
    assert "Julián Ríos" in error["mensaje"] and "12:30" in error["mensaje"]
    assert len(e.envios()) == 1


# --- CL-02: versión definitiva ----------------------------------------------------------


def test_cl02_dietas_con_version_no_definitiva_dan_409_antes_del_corte(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)], version_estado="vigente")[
        "dietas"
    ]
    e.reloj.ahora = bog(12, 30)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.ANTES_DEL_CORTE
    assert e.dieta_estado(dieta) == ("programada", None)


def test_cl02_solo_peticiones_se_envian_antes_del_corte(entorno):
    e = entorno
    e.programar([], version_estado="vigente")
    _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(10, 0)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    assert r.json()["version"] is None


# --- CL-03 y S-15: envío tardío y vencido ------------------------------------------------


def test_s15_envio_despues_del_fin_y_antes_del_limite_es_tardio(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    almuerzo = e.franjas_info["Almuerzo"]
    e.reloj.ahora = almuerzo.fin + timedelta(minutes=10)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    assert r.json()["tardio"] is True
    assert e.envios()[0].tardio is True


def test_s15_en_el_inicio_del_limite_todavia_se_acepta(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.reloj.ahora = _limite_almuerzo(e)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    assert r.json()["tardio"] is True


def test_s15_despues_del_limite_da_409_envio_vencido_y_no_crea_envio(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = _limite_almuerzo(e) + timedelta(minutes=1)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    error = _error(r)
    assert error["codigo"] == Codigos.ENVIO_VENCIDO
    assert "15:00" in error["mensaje"]
    assert e.dieta_estado(dieta) == ("programada", None)
    assert e.envios() == []


# --- CL-06, CL-07, CL-08: envío individual ----------------------------------------------


def test_envio_individual_confirma_dieta_y_peticion_con_bitacora_y_evento(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(12, 30)

    r = e.post(CONTRATISTA, _individual(e, [("dieta", dieta), ("peticion", peticion)]))

    assert r.status_code == 201, r.text
    assert r.json()["elementos"] == {"dietas": 1, "observaciones": 0, "peticiones": 1}
    assert e.dieta_estado(dieta)[0] == "enviada"
    with e.fabrica() as db:
        bitacora = db.scalars(select(Bitacora).where(Bitacora.tabla == "envio")).all()
        eventos = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "envio_confirmado")
        ).all()
        assert len(bitacora) == 1 and bitacora[0].accion == "confirmar"
        assert len(eventos) == 1


def test_cl06_elemento_de_otra_franja_responde_400(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)], franja="Desayuno")["dietas"]

    r = e.post(CONTRATISTA, _individual(e, [("dieta", dieta)]))

    assert r.status_code == 400
    assert e.dieta_estado(dieta) == ("programada", None)


def test_cl07_lote_con_un_elemento_ya_enviado_no_envia_ninguno(entorno):
    e = entorno
    primera, segunda = e.programar(
        [
            ("dieta", "programada", e.paciente_id),
            ("dieta", "programada", e.paciente_sin_prioridad_id),
        ]
    )["dietas"]
    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _individual(e, [("dieta", primera)])).status_code == 201

    r = e.post(CONTRATISTA, _individual(e, [("dieta", primera), ("dieta", segunda)]))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.YA_ENVIADO
    assert "Julián Ríos" in _error(r)["mensaje"]
    assert e.dieta_estado(segunda) == ("programada", None)
    assert len(e.envios()) == 1


def test_cl08_nada_via_oral_no_se_envia_en_individual(entorno):
    e = entorno
    (nvo,) = e.programar([("nvo", "programada", e.paciente_id)])["dietas"]

    r = e.post(CONTRATISTA, _individual(e, [("dieta", nvo)]))

    assert r.status_code == 400
    assert e.dieta_estado(nvo) == ("programada", None)


# --- CL-09, permisos, cuerpo e idempotencia --------------------------------------------


def test_cl09_periodo_en_revision_responde_409(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("en_revision")

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.PERIODO_EN_REVISION


def test_enfermeria_no_puede_confirmar_envios(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])

    r = e.post(ENFERMERIA, _seccion(e))

    assert r.status_code == 403


def test_sin_idempotency_key_responde_400(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])

    r = e.post(CONTRATISTA, _seccion(e), clave=None)

    assert r.status_code == 400


def test_misma_clave_devuelve_la_misma_respuesta_sin_repetir_el_envio(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.reloj.ahora = bog(12, 30)

    primera = e.post(CONTRATISTA, _seccion(e), clave="clave-fija-envio-1")
    segunda = e.post(CONTRATISTA, _seccion(e), clave="clave-fija-envio-1")

    assert primera.status_code == segunda.status_code == 201
    assert primera.json()["id"] == segunda.json()["id"]
    assert len(e.envios()) == 1


def test_d1_envio_individual_de_dos_pisos_responde_400(entorno):
    from sgda.modulos.programacion.modelos import Area, Seccion, Servicio

    e = entorno
    with e.fabrica() as db:
        area_id = db.scalar(select(Area.id).limit(1))
        servicio = Servicio(area_id=area_id, piso=99, nombre="Piso 99")
        db.add(servicio)
        db.flush()
        seccion = Seccion(
            servicio_id=servicio.id, codigo="99X", nombre="NOVENA", asignada_a_mano=False, version=1
        )
        db.add(seccion)
        db.commit()
        otro_servicio, otra_seccion = servicio.id, seccion.id
    (de_este_piso,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    (de_otro_piso,) = e.programar(
        [("dieta", "programada", e.paciente_sin_prioridad_id)],
        servicio_id=otro_servicio,
        seccion_id=otra_seccion,
    )["dietas"]

    r = e.post(
        CONTRATISTA,
        _individual(e, [("dieta", de_este_piso), ("dieta", de_otro_piso)]),
    )

    assert r.status_code == 400
    assert e.dieta_estado(de_este_piso) == ("programada", None)
    assert e.envios() == []


def _ultima_normal(e) -> str:
    normales = sorted(
        (f for f in e.franjas_info.values() if f.tipo == "normal"), key=lambda f: f.inicio
    )
    return normales[-1].nombre


def test_f1_falta_la_franja_del_dia_siguiente_responde_500_con_codigo(entorno, monkeypatch):
    from sgda.modulos.envios import servicio

    e = entorno
    original = servicio._franjas
    monkeypatch.setattr(
        servicio,
        "_franjas",
        lambda db, fecha: [] if fecha == DIA + timedelta(days=1) else original(db, fecha),
    )
    e.programar([("dieta", "programada", e.paciente_id)], franja=_ultima_normal(e))
    r = e.post(
        CONTRATISTA,
        {**_seccion(e), "franja_id": e.franjas[_ultima_normal(e)]},
    )

    assert r.status_code == 500
    assert _error(r)["codigo"] == Codigos.CONFIGURACION_INCOMPLETA
    assert e.envios() == []


@pytest.mark.concurrencia
def test_cl04_dos_envios_de_la_misma_seccion_a_la_vez_una_gana_y_la_otra_409(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)

    def confirmar():
        return e.post(CONTRATISTA, _seccion(e)).status_code

    estados = sorted(dos_peticiones_a_la_vez(confirmar, confirmar))

    assert estados == [201, 409]
    assert e.dieta_estado(dieta) == ("enviada", e.envios()[0].id)
    assert len(e.envios()) == 1


# --- H-P5-6: periodo aprobado y periodo en cierre -----------------------------------------


def test_cl09_periodo_aprobado_responde_409_periodo_aprobado(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("aprobado")

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.PERIODO_APROBADO


def test_cl09_periodo_cerrando_responde_409_tarea_en_curso(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("cerrando")

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.TAREA_EN_CURSO


# --- S-30 y S-33 con el nombre que pide la guía (§8) -------------------------------------


def test_s30_dos_registros_del_mismo_paciente_se_envian_los_dos(entorno):
    e = entorno
    primero, segundo = e.programar(
        [("dieta", "programada", e.paciente_id), ("dieta", "programada", e.paciente_id)]
    )["dietas"]
    e.reloj.ahora = bog(12, 30)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    assert r.json()["elementos"]["dietas"] == 2
    assert e.dieta_estado(primero)[0] == "enviada"
    assert e.dieta_estado(segundo)[0] == "enviada"


def test_s33_nada_via_oral_no_entra_en_envio_por_seccion_pero_si_sus_observaciones(entorno):
    e = entorno
    nvo, _ = e.programar(
        [
            ("nvo", "programada", e.paciente_sin_prioridad_id),
            ("dieta", "programada", e.paciente_id),
        ],
        observaciones=[("GEL", "programada")],
    )["dietas"]
    e.reloj.ahora = bog(12, 30)

    r = e.post(CONTRATISTA, _seccion(e))

    assert r.status_code == 201, r.text
    assert e.dieta_estado(nvo) == ("programada", None)
    assert r.json()["elementos"]["observaciones"] == 1
