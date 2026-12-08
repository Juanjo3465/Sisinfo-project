from __future__ import annotations

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import (
    Codigos,
    Conflicto,
    NoEncontrado,
    SinPermiso,
    registrar_manejadores_error,
)
from sgda.core.modelos import EventoPendiente
from sgda.core.seguridad import usuario_actual
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.api import router
from sgda.modulos.programacion.esquemas import (
    FiltrosConsumos,
    FiltrosDietas,
    FiltrosPacientes,
    FiltrosProgramacion,
)
from sgda.modulos.programacion.modelos import DietaProgramada, ObservacionDieta

from .test_versiones_t4 import (
    ANTES_DEL_CORTE,
    DESPUES_DEL_CORTE,
    FECHA,
    PERMISOS,
    _primera_version,
    _usuario,
    base,
)

NUTRICION = PERMISOS | {"dietas.consultar", "dietas.cancelar", "peticiones.registrar"}
HOTELERIA = frozenset({"dietas.consultar", "cargas.consultar_todas"})
CONTRATISTA = frozenset({"dietas.consultar", "envios.confirmar"})

assert base


@pytest.fixture
def publicada(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db:
        dietas = {
            d.paciente_id: d.id
            for d in db.scalars(
                select(DietaProgramada).where(DietaProgramada.version_id == version["id"])
            )
        }
    return {**base, "version": version["id"], "dietas": dietas}


def _programacion(fabrica_sesion_pruebas, datos, permisos, **filtros) -> dict:
    with fabrica_sesion_pruebas() as db:
        return servicio.programacion_del_dia(
            db,
            _usuario(datos, permisos),
            FiltrosProgramacion(fecha=FECHA, franja_id=datos["almuerzo"], **filtros),
        )


def test_programacion_agrupada_por_piso_y_seccion_en_orden_de_prioridad(
    fabrica_sesion_pruebas, publicada
):
    lista = _programacion(fabrica_sesion_pruebas, publicada, CONTRATISTA)
    assert lista["definitiva"] is False
    assert lista["version"]["id"] == publicada["version"]
    assert [s["piso"] for s in lista["servicios"]] == [5, 12]
    quinto = lista["servicios"][0]["secciones"][0]
    assert quinto["codigo"] == "05C"
    assert [d["paciente"]["nombre"] for d in quinto["dietas"]] == [
        "LUIS PRUEBA DOS",
        "ANA PRUEBA UNO",
    ]
    luis, ana = quinto["dietas"]
    assert luis["prioridad"] == {"orden": 2, "criterio": "Adultos mayores"}
    assert luis["dieta"]["nombre"] == "HIPOGLUCIDA"
    assert ana["adicionales"][0]["producto"]["nombre"] == "PALETA DE AGUA"
    assert ana["restricciones"] == "NO LACTEOS"
    assert ana["cama"] == "50501"


def test_hoteleria_no_recibe_datos_de_salud(fabrica_sesion_pruebas, publicada):
    lista = _programacion(fabrica_sesion_pruebas, publicada, HOTELERIA)
    dieta = lista["servicios"][0]["secciones"][0]["dietas"][0]
    for campo in ("dieta_texto", "observaciones", "restricciones", "area_servicio"):
        assert campo not in dieta
    assert dieta["dieta"]["nombre"] == "HIPOGLUCIDA"


def test_filtros_de_la_programacion(fabrica_sesion_pruebas, publicada):
    prioritarias = _programacion(fabrica_sesion_pruebas, publicada, CONTRATISTA, prioritaria=True)
    nombres = [
        d["paciente"]["nombre"]
        for s in prioritarias["servicios"]
        for sec in s["secciones"]
        for d in sec["dietas"]
    ]
    assert nombres == ["LUIS PRUEBA DOS"]
    con_extras = _programacion(fabrica_sesion_pruebas, publicada, CONTRATISTA, con_extras=True)
    assert [
        d["paciente"]["nombre"]
        for s in con_extras["servicios"]
        for sec in s["secciones"]
        for d in sec["dietas"]
    ] == ["ANA PRUEBA UNO"]
    sin_version = servicio.programacion_del_dia
    with fabrica_sesion_pruebas() as db:
        vacia = sin_version(
            db,
            _usuario(publicada, CONTRATISTA),
            FiltrosProgramacion(fecha=date(2026, 12, 21), franja_id=publicada["almuerzo"]),
        )
    assert vacia == {
        "version": None,
        "definitiva": False,
        "corte": "2026-12-21T14:00:00Z",
        "servicios": [],
    }


def test_historial_de_dietas_con_filtros(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        usuario = _usuario(publicada, NUTRICION)
        todas = servicio.listar_dietas(db, usuario, FiltrosDietas())
        assert todas["total"] == 3
        prioritarias = servicio.listar_dietas(db, usuario, FiltrosDietas(prioritaria=True))
        assert [d["paciente"]["nombre"] for d in prioritarias["elementos"]] == ["LUIS PRUEBA DOS"]
        por_cama = servicio.listar_dietas(db, usuario, FiltrosDietas(q="1227"))
        assert [d["cama"] for d in por_cama["elementos"]] == ["122701"]
        por_nombre = servicio.listar_dietas(db, usuario, FiltrosDietas(q="ana"))
        assert [d["paciente"]["nombre"] for d in por_nombre["elementos"]] == ["ANA PRUEBA UNO"]
        otra_fecha = servicio.listar_dietas(db, usuario, FiltrosDietas(desde=date(2026, 12, 21)))
        assert otra_fecha["total"] == 0


def test_detalle_de_una_dieta(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        detalle = servicio.obtener_dieta(
            db, _usuario(publicada, NUTRICION), publicada["dietas"][publicada["ana"]]
        )
        hoteleria = servicio.obtener_dieta(
            db, _usuario(publicada, HOTELERIA), publicada["dietas"][publicada["ana"]]
        )
        with pytest.raises(NoEncontrado):
            servicio.obtener_dieta(db, _usuario(publicada, NUTRICION), 999999)
    assert detalle["version"]["estado"] == "vigente"
    assert detalle["observaciones"] == "LLEVAR CALIENTE; + PALETA DE AGUA"
    assert detalle["area_servicio"] == "ESTANCIA GENERAL"
    assert detalle["seccion"]["codigo"] == "05C"
    assert detalle["peticiones"] == []
    assert "observaciones" not in hoteleria


def _cancelar(fabrica_sesion_pruebas, datos, dieta_id, ahora=ANTES_DEL_CORTE, permisos=NUTRICION):
    with fabrica_sesion_pruebas() as db, db.begin():
        return servicio.cancelar_dieta(
            db, _usuario(datos, permisos), dieta_id, "Paciente en ayuno", ahora
        )


def test_cancelar_una_dieta_cancela_sus_adicionales(fabrica_sesion_pruebas, publicada):
    dieta_id = publicada["dietas"][publicada["ana"]]
    cancelada = _cancelar(fabrica_sesion_pruebas, publicada, dieta_id)
    assert cancelada["estado"] == "cancelada"
    assert cancelada["cancelacion"]["motivo"] == "Paciente en ayuno"
    assert [a["estado"] for a in cancelada["adicionales"]] == ["cancelada"]
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(EventoPendiente).where(EventoPendiente.nombre == "dieta_cancelada"))
        assert {
            o.estado
            for o in db.scalars(
                select(ObservacionDieta).where(ObservacionDieta.dieta_programada_id == dieta_id)
            )
        } == {"cancelada"}
    with pytest.raises(Conflicto) as error:
        _cancelar(fabrica_sesion_pruebas, publicada, dieta_id)
    assert error.value.codigo == Codigos.OPERACION_NO_PERMITIDA


def test_cancelar_despues_del_corte_es_edicion_vencida(fabrica_sesion_pruebas, publicada):
    with pytest.raises(Conflicto) as error:
        _cancelar(
            fabrica_sesion_pruebas,
            publicada,
            publicada["dietas"][publicada["luis"]],
            DESPUES_DEL_CORTE,
        )
    assert error.value.codigo == Codigos.EDICION_VENCIDA


def test_no_se_cancela_una_dieta_enviada(fabrica_sesion_pruebas, publicada):
    dieta_id = publicada["dietas"][publicada["luis"]]
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(DietaProgramada, dieta_id).estado = "enviada"
    with pytest.raises(Conflicto) as error:
        _cancelar(fabrica_sesion_pruebas, publicada, dieta_id)
    assert error.value.codigo == Codigos.YA_ENVIADO


def test_cancelar_exige_el_permiso_del_usuario(fabrica_sesion_pruebas, publicada):
    with pytest.raises(SinPermiso):
        _cancelar(
            fabrica_sesion_pruebas,
            publicada,
            publicada["dietas"][publicada["luis"]],
            permisos=PERMISOS | {"dietas.consultar"},
        )


def test_buscar_pacientes_y_ficha(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        usuario = _usuario(publicada, NUTRICION)
        encontrados = servicio.buscar_pacientes(db, usuario, FiltrosPacientes(q="prueba"))
        assert [p["nombre"] for p in encontrados["elementos"]] == [
            "ANA PRUEBA UNO",
            "LUIS PRUEBA DOS",
            "SOFIA PRUEBA TRES",
        ]
        luis = encontrados["elementos"][1]
        assert luis["prioridad"] == {"orden": 2, "criterio": "Adultos mayores"}
        assert (luis["servicio"]["piso"], luis["seccion"]["codigo"], luis["cama"]) == (
            5,
            "05C",
            "50502",
        )
        ficha = servicio.ficha_paciente(db, usuario, publicada["luis"], hoy=FECHA)
        assert ficha["edad"] == 72
        assert [d["dieta"]["nombre"] for d in ficha["dietas_de_hoy"]] == ["HIPOGLUCIDA"]
        consumos = servicio.consumos_paciente(db, usuario, publicada["luis"], FiltrosConsumos())
        assert consumos["total"] == 1
        assert consumos["peticiones"] == []
        with pytest.raises(NoEncontrado):
            servicio.ficha_paciente(db, usuario, 999999)
        with pytest.raises(SinPermiso):
            servicio.buscar_pacientes(db, _usuario(publicada, HOTELERIA), FiltrosPacientes(q="x"))


def test_api_de_consultas(fabrica_sesion_pruebas, publicada):
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    app.dependency_overrides[usuario_actual] = lambda: _usuario(publicada, NUTRICION)
    cliente = TestClient(app)

    r = cliente.get(f"/programacion?fecha={FECHA}&franja_id={publicada['almuerzo']}")
    assert r.status_code == 200, r.text
    assert cliente.get("/programacion").status_code == 400
    assert cliente.get("/dietas-programadas?estado=programada").json()["total"] == 3
    assert cliente.get("/dietas-programadas?inventado=1").status_code == 400
    dieta_id = publicada["dietas"][publicada["sofia"]]
    assert cliente.get(f"/dietas-programadas/{dieta_id}").status_code == 200
    assert cliente.get("/pacientes?q=sofia").json()["elementos"][0]["cama"] == "122701"
    assert cliente.get(f"/pacientes/{publicada['sofia']}").status_code == 200
    assert cliente.get(f"/pacientes/{publicada['sofia']}/consumos").json()["total"] == 1
    r = cliente.post(
        f"/dietas-programadas/{dieta_id}/cancelar",
        json={"motivo": "No"},
        headers={"Idempotency-Key": "cancelar-0001"},
    )
    assert r.status_code == 400


def test_ficha_paciente_dado_de_alta(fabrica_sesion_pruebas, publicada):
    from sgda.modulos.programacion.modelos import Paciente

    with fabrica_sesion_pruebas() as db, db.begin():
        egresado = Paciente(
            historia_clinica="9999000011",
            nombre="PACIENTE EGRESADO",
        )
        db.add(egresado)
        db.flush()
        egresado_id = egresado.id

    with fabrica_sesion_pruebas() as db:
        ficha = servicio.ficha_paciente(db, _usuario(publicada, NUTRICION), egresado_id, hoy=FECHA)
        assert ficha["id"] == egresado_id
        assert ficha["activo_en_censo"] is False
        assert ficha["area"] is None
        assert ficha["servicio"] is None
        assert ficha["seccion"] is None
        assert ficha["cama"] is None
        assert ficha["dietas_de_hoy"] == []


def test_cancelar_en_periodo_cerrando_da_409_tarea_en_curso(fabrica_sesion_pruebas, publicada):
    from datetime import date

    from sgda.modulos.parametros.modelos import Contrato, Periodo

    with fabrica_sesion_pruebas() as db, db.begin():
        contrato_id = db.scalar(select(Contrato.id))
        db.add(
            Periodo(
                contrato_id=contrato_id,
                nombre="Diciembre 2026",
                tipo="mensual",
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
                estado="cerrando",
            )
        )

    with fabrica_sesion_pruebas() as db:
        with pytest.raises(Conflicto) as error:
            servicio.cancelar_dieta(
                db,
                _usuario(publicada, NUTRICION | {"dietas.cancelar"}),
                publicada["dietas"][publicada["ana"]],
                "Cierre en curso",
                ahora=ANTES_DEL_CORTE,
            )
        assert error.value.codigo == Codigos.TAREA_EN_CURSO


def test_gancho_enriquecedor_envios_y_campos_salud(fabrica_sesion_pruebas, publicada, monkeypatch):
    from sgda.modulos.programacion import servicio as srv

    def _enriquecer(_db, dieta_ids):
        return {did: {"id": 500 + did, "estado": "enviada"} for did in dieta_ids}

    monkeypatch.setitem(srv._ganchos, "enriquecedor_envios", _enriquecer)
    with fabrica_sesion_pruebas() as db:
        dieta_id = publicada["dietas"][publicada["ana"]]
        detalle = srv.obtener_dieta(db, _usuario(publicada, NUTRICION), dieta_id)
        assert detalle["envio"] == {"id": 500 + dieta_id, "estado": "enviada"}
        assert "numero_ingreso" in detalle
        assert "dietas_reconocidas" in detalle

        detalle_hot = srv.obtener_dieta(db, _usuario(publicada, HOTELERIA), dieta_id)
        assert detalle_hot["envio"] == {"id": 500 + dieta_id, "estado": "enviada"}
        assert "numero_ingreso" not in detalle_hot
        assert "dietas_reconocidas" not in detalle_hot
