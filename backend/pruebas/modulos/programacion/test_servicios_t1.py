from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import sgda.modulos.acceso.servicio  # noqa: F401
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.programacion.api import router
from sgda.modulos.programacion.modelos import Area, CriterioPrioridad, Seccion, Servicio


def _usuario(rol: str) -> UsuarioActual:
    return UsuarioActual(
        id=1,
        usuario="prueba",
        nombre="Prueba",
        rol=rol,
        rol_base=rol,
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )


@pytest.fixture
def datos(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db:
        hosp = Area(codigo="hospitalizacion", nombre="Hospitalización")
        urg = Area(codigo="urgencias", nombre="Urgencias")
        db.add_all([hosp, urg])
        db.flush()

        uci = CriterioPrioridad(
            codigo="uci",
            nombre="UCI",
            tipo="seccion",
            patron_nombre="UCI%",
            orden=4,
            activo=True,
        )
        db.add(uci)
        db.flush()

        piso12 = Servicio(area_id=hosp.id, piso=12, nombre="Piso 12")
        piso2 = Servicio(area_id=hosp.id, piso=2, nombre="Piso 2")
        urg1 = Servicio(area_id=urg.id, piso=1, nombre="Urgencias")
        db.add_all([piso12, piso2, urg1])
        db.flush()

        db.add_all(
            [
                Seccion(
                    servicio_id=piso12.id,
                    codigo="12S",
                    nombre="DOCE SUR",
                    asignada_a_mano=False,
                ),
                Seccion(
                    servicio_id=piso12.id,
                    codigo="12N",
                    nombre="DOCE NORTE",
                    asignada_a_mano=False,
                ),
                Seccion(
                    servicio_id=piso2.id,
                    codigo="02C",
                    nombre="UCI POS QUIRURGICA",
                    criterio_prioridad_id=uci.id,
                    asignada_a_mano=False,
                ),
                Seccion(
                    servicio_id=urg1.id,
                    codigo="URG1",
                    nombre="URGENCIAS ADULTOS",
                    asignada_a_mano=False,
                ),
            ]
        )
        db.commit()


def _app(fabrica_sesion_pruebas, usuario: UsuarioActual | None) -> FastAPI:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    if usuario is not None:
        app.dependency_overrides[usuario_actual] = lambda: usuario
    return app


@pytest.mark.parametrize("rol", ["nutricion", "enfermeria", "contratista", "hoteleria"])
def test_devuelve_el_arbol_ordenado_con_prioridad(fabrica_sesion_pruebas, datos, rol):
    cliente = TestClient(_app(fabrica_sesion_pruebas, _usuario(rol)))

    respuesta = cliente.get("/servicios")

    assert respuesta.status_code == 200
    areas = respuesta.json()["areas"]
    assert [a["codigo"] for a in areas] == ["hospitalizacion", "urgencias"]

    hosp = areas[0]
    assert [s["piso"] for s in hosp["servicios"]] == [2, 12]

    piso2, piso12 = hosp["servicios"]
    assert [s["codigo"] for s in piso12["secciones"]] == ["12N", "12S"]
    assert piso12["secciones"][0]["prioridad"] is None

    uci = piso2["secciones"][0]
    assert uci["codigo"] == "02C"
    assert uci["prioridad"] == {
        "id": uci["prioridad"]["id"],
        "codigo": "uci",
        "nombre": "UCI",
        "orden": 4,
        "activo": True,
    }
    assert uci["asignada_a_mano"] is False

    assert [s["codigo"] for s in areas[1]["servicios"][0]["secciones"]] == ["URG1"]


def test_sin_datos_devuelve_lista_vacia(fabrica_sesion_pruebas, esquema_creable):
    cliente = TestClient(_app(fabrica_sesion_pruebas, _usuario("nutricion")))

    respuesta = cliente.get("/servicios")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"areas": []}


def test_sin_sesion_responde_401(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    cliente = TestClient(_app(fabrica_sesion_pruebas, usuario=None))

    respuesta = cliente.get("/servicios")

    assert respuesta.status_code == 401
    assert respuesta.json()["error"]["codigo"] == "sin_sesion"
