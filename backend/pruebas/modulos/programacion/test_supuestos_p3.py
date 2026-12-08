from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.convenios.modelos import ServicioMedico
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion.lector import LECTORES_DINAMICA
from sgda.modulos.programacion.modelos import (
    DietaProgramada,
    Especialidad,
    RegistroCenso,
)

from .test_consultas_t5 import _cancelar, publicada
from .test_versiones_t4 import FECHA, _carga, base

assert base
assert publicada


def test_s12_especialidades_del_censo_en_su_propio_catalogo(fabrica_sesion_pruebas, base):
    assert Especialidad.__tablename__ != ServicioMedico.__tablename__
    destinos = {
        fk.column.table.name for fk in RegistroCenso.__table__.c.especialidad_id.foreign_keys
    }
    assert destinos == {Especialidad.__tablename__}
    with fabrica_sesion_pruebas() as db:
        assert db.scalars(select(Especialidad.nombre)).all() == ["MEDICINA"]
        registros = db.scalars(select(RegistroCenso)).all()
        assert registros
        assert {r.especialidad_id for r in registros} == {
            db.scalar(select(Especialidad.id).where(Especialidad.nombre == "MEDICINA"))
        }


def test_s13_cancelar_la_dieta_no_cancela_las_peticiones_extra(fabrica_sesion_pruebas, publicada):
    dieta_id = publicada["dietas"][publicada["ana"]]
    with fabrica_sesion_pruebas() as db, db.begin():
        dieta = db.get(DietaProgramada, dieta_id)
        peticion = PeticionExtra(
            paciente_id=dieta.paciente_id,
            servicio_id=dieta.servicio_id,
            seccion_id=dieta.seccion_id,
            cama_id=dieta.cama_id,
            menu_dieta_id=publicada["PALETA DE AGUA"],
            es_dieta=False,
            cantidad=1,
            fecha=FECHA,
            entrega_tipo="franja",
            hora_entrega=datetime(2026, 12, 20, 17, 0),
            franja_id=publicada["almuerzo"],
            estado="registrada",
            registrada_por=publicada["usuario"],
            registrada_en=datetime(2026, 12, 20, 12, 0),
        )
        db.add(peticion)
        db.flush()
        peticion_id = peticion.id
    cancelada = _cancelar(fabrica_sesion_pruebas, publicada, dieta_id)
    assert cancelada["estado"] == "cancelada"
    with fabrica_sesion_pruebas() as db:
        assert db.get(PeticionExtra, peticion_id).estado == "registrada"


def test_s21_urgencias_recibe_la_dieta_que_pide_su_lista(fabrica_sesion_pruebas, base):
    urgencias = next(lector for lector in LECTORES_DINAMICA if lector.area == "urgencias")
    hospitalizacion = next(
        lector for lector in LECTORES_DINAMICA if lector.area == "hospitalizacion"
    )
    datos = {
        "numero_fila": 1,
        "seccion_codigo": "URG1",
        "seccion_nombre": "URGENCIAS",
        "cama": "U-07",
        "paciente": "PEDRO PRUEBA CUATRO",
        "dieta_texto": "HIPOGLUCIDA",
        "area_servicio": "URGENCIAS",
        "registro": 1,
        "ordenada_en": "2026-12-19T15:43",
        "ordenada_texto": "",
        "observaciones_texto": "",
        "restricciones": "",
    }
    vinculos = {}
    for lector in (urgencias, hospitalizacion):
        with fabrica_sesion_pruebas() as db, db.begin():
            carga = _carga(
                db,
                base["usuario"],
                lector.tipo,
                fecha_servicio=FECHA,
                franja_id=base["almuerzo"],
            )
            contexto = cargas.ContextoCarga(
                carga_id=carga.id,
                tipo=carga.tipo,
                subtipo=None,
                cargada_por=base["usuario"],
                fecha_servicio=FECHA,
                franja_id=base["almuerzo"],
            )
            resultado = lector.validar(
                db, contexto, cargas.FilaLeida(numero_fila=1, datos=dict(datos))
            )
            vinculos[lector.area] = resultado.vinculos
    assert vinculos["urgencias"]["menu_dieta_id"] == base["HIPOGLUCIDA"]
    assert vinculos["urgencias"]["menu_dieta_id"] == vinculos["hospitalizacion"]["menu_dieta_id"]
