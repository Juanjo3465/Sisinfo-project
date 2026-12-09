"""Semillas de envíos [guía P5 T3c]: un envío a tiempo, uno tardío y una marca «no
elaborada» sobre dos secciones; idempotentes. Contra MySQL 8."""

from __future__ import annotations

from sqlalchemy import select

from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.parametros.modelos import Periodo  # noqa: F401
from sgda.modulos.programacion.modelos import Area, DietaProgramada, Seccion, Servicio
from sgda.semillas import ID_SISTEMA, Contexto
from sgda.semillas import envios as semilla

from .conftest import DIA
from .test_confirmar_t2a import _individual  # noqa: F401


def _otra_seccion(e) -> int:
    with e.fabrica() as db:
        area_id = db.scalar(select(Area.id).limit(1))
        servicio = Servicio(area_id=area_id, piso=98, nombre="Piso 98")
        db.add(servicio)
        db.flush()
        seccion = Seccion(
            servicio_id=servicio.id, codigo="98X", nombre="OCTAVA", asignada_a_mano=False, version=1
        )
        db.add(seccion)
        db.commit()
        return seccion.id


def _sembrar(e) -> None:
    with e.fabrica() as db:
        semilla.sembrar(Contexto(db=db, entorno="desarrollo", clave_hash="x"))
        db.commit()


def test_semilla_crea_envio_a_tiempo_tardio_y_marca_no_elaborada(entorno, monkeypatch):
    e = entorno
    monkeypatch.setattr(parametros, "fecha_hoy", lambda: DIA)
    (en_primera,) = e.programar([("dieta", "programada", e.paciente_id)])["dietas"]
    otra = _otra_seccion(e)
    en_segunda = e.programar(
        [
            ("dieta", "programada", e.paciente_sin_prioridad_id),
            ("dieta", "programada", e.paciente_sin_prioridad_id),
        ],
        servicio_id=None,
        seccion_id=otra,
    )["dietas"]

    _sembrar(e)

    envios = {x.tardio: x for x in e.envios()}
    assert set(envios) == {False, True}
    assert envios[False].confirmado_por == ID_SISTEMA
    assert envios[True].origen == "sistema"
    assert e.dieta_estado(en_primera)[0] == "enviada"
    with e.fabrica() as db:
        estados = [db.get(DietaProgramada, i).estado for i in en_segunda]
    assert sorted(estados) == ["enviada", "no_elaborada"]


def test_semilla_es_idempotente(entorno, monkeypatch):
    e = entorno
    monkeypatch.setattr(parametros, "fecha_hoy", lambda: DIA)
    e.programar([("dieta", "programada", e.paciente_id)])

    _sembrar(e)
    _sembrar(e)

    assert len(e.envios()) == 1
