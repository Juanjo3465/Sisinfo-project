"""Exportaciones de `liquidacion`: rutas 202 y trabajo `exportar_liquidacion` [API 13], T4."""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from sgda.core.modelos import Trabajo
from sgda.core.seguridad import usuario_actual
from sgda.core.trabajos import TrabajoTomado
from sgda.modulos.liquidacion import trabajos as trabajos_liquidacion

from .conftest import crear_periodo, crear_servicio, hoteleria, otro_rol

BASE = "/api/v1"


@pytest.fixture
def periodo(entorno):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        crear_servicio(db, pid, date(2026, 3, 1), "1000", franja_id=1)
        crear_servicio(db, pid, date(2026, 3, 3), "2000", franja_id=2, impuesto="8")
    return pid


def _trabajos(entorno):
    with entorno() as db:
        return list(db.scalars(select(Trabajo).order_by(Trabajo.id)))


def test_exportar_periodo_responde_202_y_encola_el_trabajo(cliente, periodo, entorno):
    _, http = cliente
    r = http.get(f"{BASE}/periodos/{periodo}/liquidacion/exportar", params={"plantilla": "matriz"})
    assert r.status_code == 202, r.text
    assert r.json()["trabajo"]["tipo"] == "exportar_liquidacion"
    (trabajo,) = _trabajos(entorno)
    assert trabajo.creado_por == hoteleria().id
    assert trabajo.datos["usuario_solicitante_id"] == hoteleria().id
    assert (trabajo.datos["plantilla"], trabajo.datos["periodo_id"]) == ("matriz", periodo)
    assert trabajo.datos["desde"] == "2026-03-01" and trabajo.datos["hasta"] == "2026-03-31"


def test_exportar_rango_usa_factura_por_defecto(cliente, periodo, entorno):
    _, http = cliente
    r = http.get(
        f"{BASE}/liquidacion/exportar", params={"desde": "2026-03-01", "hasta": "2026-03-31"}
    )
    assert r.status_code == 202, r.text
    (trabajo,) = _trabajos(entorno)
    assert trabajo.datos["plantilla"] == "factura" and "periodo_id" not in trabajo.datos


@pytest.mark.parametrize(
    "ruta,params",
    [
        ("/liquidacion/exportar", {"plantilla": "otra"}),
        ("/liquidacion/exportar", {"formato": "pdf"}),
        ("/liquidacion/exportar", {"desde": "2026-01-01", "hasta": "2027-01-02"}),
        ("/liquidacion/exportar", {"filtro_inventado": "x"}),
    ],
)
def test_parametros_invalidos_dan_400_y_no_encolan(cliente, entorno, ruta, params):
    _, http = cliente
    assert http.get(f"{BASE}{ruta}", params=params).status_code == 400
    assert _trabajos(entorno) == []


def test_exportar_periodo_inexistente_da_404_y_otro_rol_403(cliente, periodo):
    app, http = cliente
    assert http.get(f"{BASE}/periodos/99999/liquidacion/exportar").status_code == 404
    app.dependency_overrides[usuario_actual] = otro_rol
    assert http.get(f"{BASE}/periodos/{periodo}/liquidacion/exportar").status_code == 403
    assert http.get(f"{BASE}/liquidacion/exportar").status_code == 403


@pytest.mark.parametrize("plantilla,hoja", [("factura", "Factura"), ("matriz", "Matriz")])
def test_el_trabajo_guarda_el_libro_a_nombre_de_quien_lo_pidio(
    entorno, periodo, monkeypatch, plantilla, hoja
):
    guardado = {}

    class _Info:
        id = 77

    def falso_guardar(db, **kw):
        guardado.update(kw, contenido=kw["flujo"].read())
        return _Info()

    monkeypatch.setattr(trabajos_liquidacion.archivos, "guardar_archivo", falso_guardar)
    tomado = TrabajoTomado(
        id=1,
        tipo="exportar_liquidacion",
        datos={
            "usuario_solicitante_id": 42,
            "plantilla": plantilla,
            "periodo_id": periodo,
            "desde": "2026-03-01",
            "hasta": "2026-03-31",
        },
        punto_control=None,
        intentos=0,
        max_intentos=3,
    )
    with entorno() as db:
        resultado = trabajos_liquidacion.exportar_liquidacion(db, tomado, "yo")
    assert resultado == {"archivo_id": 77, "plantilla": plantilla}
    assert guardado["subido_por"] == 42
    assert guardado["clase"] == "exportacion"
    assert guardado["expira_en"] is not None
    assert guardado["nombre_original"].endswith(".xlsx")
    libro = load_workbook(io.BytesIO(guardado["contenido"]))
    assert libro.sheetnames == [hoja]
