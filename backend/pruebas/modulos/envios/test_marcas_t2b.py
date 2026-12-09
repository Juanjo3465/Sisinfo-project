"""`POST /marcas-entrega` contra MySQL 8 [guía P5 T2b: CL-04, CL-05, CL-08, CL-09].

Usuarios sintéticos: `jrios.ext` contratista (`entregas.marcar`); `dsuarez`
enfermería (sin permiso)."""

from __future__ import annotations

from sqlalchemy import select

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos
from sgda.core.modelos import EventoPendiente
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.peticiones.modelos import PeticionExtra

from .conftest import CONTRATISTA, ENFERMERIA, bog
from .test_confirmar_t2a import _error, _individual, _peticion_almuerzo


def _marca(e, clase: str, id_: int, marca: str, justificacion: str = "Causa de prueba"):
    return {"marca": marca, "clase": clase, "id": id_, "justificacion": justificacion}


def _enviar(e, dieta_id: int):
    r = e.post(CONTRATISTA, _individual(e, [("dieta", dieta_id)]))
    assert r.status_code == 201, r.text


def test_no_elaborada_de_dieta_programada_queda_marcada_con_bitacora_y_evento(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(11, 0)

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada", "Se cayó la olla"))

    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "no_elaborada"
    assert r.json()["marcada_por"]["nombre"] == "Julián Ríos"
    assert e.dieta_estado(dieta) == ("no_elaborada", None)
    with e.fabrica() as db:
        bitacora = db.scalars(select(Bitacora).where(Bitacora.accion == "marcar_entrega")).all()
        eventos = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "entrega_marcada")
        ).all()
        assert len(bitacora) == 1 and bitacora[0].tabla == "dieta_programada"
        assert len(eventos) == 1


def test_no_entregada_de_dieta_enviada(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)
    _enviar(e, dieta)

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_entregada", "No llegó al piso"))

    assert r.status_code == 200, r.text
    assert e.dieta_estado(dieta)[0] == "no_entregada"


def test_cl05_no_elaborada_sobre_dieta_enviada_da_409(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(12, 30)
    _enviar(e, dieta)

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada"))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.OPERACION_NO_PERMITIDA
    assert e.dieta_estado(dieta)[0] == "enviada"


def test_cl05_no_entregada_sobre_dieta_programada_da_409(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_entregada"))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.OPERACION_NO_PERMITIDA


def test_cl05_justificacion_vacia_da_400(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada", "   "))

    assert r.status_code == 400
    assert e.dieta_estado(dieta) == ("programada", None)


def test_marca_desconocida_da_400(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "entregada"))

    assert r.status_code == 400


def test_cl08_nada_via_oral_no_se_marca(entorno):
    e = entorno
    (nvo,) = e.programar([("nvo", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", nvo, "no_elaborada"))

    assert r.status_code == 400
    assert e.dieta_estado(nvo) == ("programada", None)


def test_marca_no_elaborada_de_peticion_registrada(entorno):
    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    e.reloj.ahora = bog(11, 0)

    r = e.marcar(CONTRATISTA, _marca(e, "peticion", peticion, "no_elaborada", "Sin insumos"))

    assert r.status_code == 200, r.text
    with e.fabrica() as db:
        assert db.get(PeticionExtra, peticion).estado == "no_elaborada"


def test_cl09_periodo_en_revision_responde_409(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.fijar_estado_periodo("en_revision")

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada"))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.PERIODO_EN_REVISION


def test_enfermeria_no_puede_marcar_entregas(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(ENFERMERIA, _marca(e, "dieta", dieta, "no_elaborada"))

    assert r.status_code == 403


def test_sin_idempotency_key_responde_400(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada"), clave=None)

    assert r.status_code == 400


def test_cl04_dos_marcas_a_la_vez_sobre_la_misma_dieta_una_gana_y_la_otra_409(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.reloj.ahora = bog(11, 0)

    def marcar():
        return e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada")).status_code

    estados = sorted(dos_peticiones_a_la_vez(marcar, marcar))

    assert estados == [200, 409]
    assert e.dieta_estado(dieta) == ("no_elaborada", None)


# --- H-P5-6: periodo aprobado y periodo en cierre en las marcas --------------------------


def test_cl09_marca_con_periodo_aprobado_responde_409_periodo_aprobado(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.fijar_estado_periodo("aprobado")

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada"))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.PERIODO_APROBADO
    assert e.dieta_estado(dieta) == ("programada", None)


def test_cl09_marca_con_periodo_cerrando_responde_409_tarea_en_curso(entorno):
    e = entorno
    (dieta,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    e.fijar_estado_periodo("cerrando")

    r = e.marcar(CONTRATISTA, _marca(e, "dieta", dieta, "no_elaborada"))

    assert r.status_code == 409
    assert _error(r)["codigo"] == Codigos.TAREA_EN_CURSO
    assert e.dieta_estado(dieta) == ("programada", None)
