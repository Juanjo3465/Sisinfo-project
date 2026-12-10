"""Consultas de `liquidacion` contra MySQL 8 [API 13], [guía P10 T2].

Requieren `SGDA_TEST_BD_URL` (ver `conftest.py` de `pruebas/`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text

from sgda.core.seguridad import usuario_actual
from sgda.core.tiempo import ahora_utc
from sgda.modulos.liquidacion import dominio, puertos, repositorio
from sgda.modulos.liquidacion.modelos import Liquidacion, LiquidacionResumen

from .conftest import crear_periodo, crear_servicio, otro_rol

BASE = "/api/v1"
D1, D2, D3 = date(2026, 3, 1), date(2026, 3, 2), date(2026, 3, 3)


def _rango(desde=D1, hasta=D3, **extra):
    return {"desde": desde.isoformat(), "hasta": hasta.isoformat(), **extra}


@pytest.fixture
def datos(entorno):
    """Un periodo con 4 filas liquidables (una con impuesto), 1 no liquidable y 1 anulada."""
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        crear_servicio(db, pid, D1, "1000", franja_id=1, area_id=1)
        crear_servicio(db, pid, D1, "2000", franja_id=2, area_id=1, impuesto="19")
        crear_servicio(db, pid, D2, "3000", franja_id=1, area_id=2, concepto="adicional")
        crear_servicio(db, pid, D3, "500", franja_id=1, area_id=2, solicitante="enfermeria")
        crear_servicio(db, pid, D2, "9999", liquidable=False)
        crear_servicio(db, pid, D2, "7777", estado="anulado")
    return pid


# --- /liquidacion -------------------------------------------------------------------


def test_totales_solo_de_lo_liquidable_y_vigente(cliente, datos):
    _, http = cliente
    r = http.get(f"{BASE}/liquidacion", params=_rango())
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["registros"] == 4
    assert c["subtotal"] == "6500.00000"
    assert c["impuestos"] == "380.00000"
    # 6500 + 380 = 6880, redondeado una sola vez a pesos.
    assert c["total"] == "6880.00"
    assert c["valor_ajustes"] == "0.00000"
    assert c["ajustes_incluidos"] == 0
    assert c["pendientes"] is False
    assert "grupos" not in c


def test_agrupar_por_dos_dimensiones(cliente, datos):
    _, http = cliente
    r = http.get(f"{BASE}/liquidacion", params=_rango(agrupar_por="concepto,franja"))
    assert r.status_code == 200, r.text
    grupos = {(g["concepto"], g["franja_id"]): g for g in r.json()["grupos"]}
    assert set(grupos) == {("dieta", 1), ("dieta", 2), ("adicional", 1)}
    assert grupos[("dieta", 1)]["registros"] == 2
    assert grupos[("dieta", 1)]["valor"] == "1500.00000"
    assert grupos[("dieta", 2)]["impuestos"] == "380.00000"


def test_incluir_no_liquidable_los_informa_aparte(cliente, datos):
    _, http = cliente
    c = http.get(f"{BASE}/liquidacion", params=_rango(incluir_no_liquidable=True)).json()
    assert c["registros"] == 4  # el total no cambia
    assert c["registros_no_liquidables"] == 1
    assert c["valor_no_liquidable"] == "9999.00000"


def test_filtros_acotan(cliente, datos):
    _, http = cliente
    c = http.get(f"{BASE}/liquidacion", params=_rango(concepto="adicional")).json()
    assert (c["registros"], c["subtotal"]) == (1, "3000.00000")


@pytest.mark.parametrize(
    "extra",
    [
        {"agrupar_por": "concepto,franja,area"},
        {"agrupar_por": "concepto,concepto"},
        {"agrupar_por": "tabla; drop"},
        {"filtro_inventado": "x"},
    ],
)
def test_agrupacion_o_filtro_no_permitido_da_400(cliente, datos, extra):
    _, http = cliente
    r = http.get(f"{BASE}/liquidacion", params=_rango(**extra))
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"


def test_rango_de_mas_de_366_dias_da_400(cliente, datos):
    _, http = cliente
    r = http.get(
        f"{BASE}/liquidacion", params=_rango(desde=date(2026, 1, 1), hasta=date(2027, 1, 2))
    )
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "rango_invalido"


def test_ajustes_del_puerto_entran_al_total_solo_sin_filtros(cliente, datos, monkeypatch):
    _, http = cliente
    monkeypatch.setattr(puertos, "_fuente_ajustes", lambda db, d, h: (Decimal("-120.5"), 2))
    c = http.get(f"{BASE}/liquidacion", params=_rango()).json()
    assert c["valor_ajustes"] == "-120.50000"
    assert c["ajustes_incluidos"] == 2
    # 6500 + 380 - 120.5 = 6759.5 -> 6760 (HALF_UP, una sola vez).
    assert c["total"] == "6760.00"
    filtrado = http.get(f"{BASE}/liquidacion", params=_rango(concepto="dieta")).json()
    assert filtrado["valor_ajustes"] == "0.00000"


def test_quien_no_es_hoteleria_recibe_403(cliente, datos):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = otro_rol
    for ruta in ("/liquidacion", "/servicios-prestados"):
        r = http.get(f"{BASE}{ruta}", params=_rango())
        assert r.status_code == 403
    assert http.get(f"{BASE}/periodos/{datos}/liquidacion").status_code == 403


# --- /servicios-prestados -----------------------------------------------------------


def test_servicios_prestados_pagina_y_orden_estable(cliente, datos):
    _, http = cliente
    r = http.get(f"{BASE}/servicios-prestados", params=_rango(tamano=2, pagina=1))
    assert r.status_code == 200, r.text
    c = r.json()
    assert (c["total"], c["pagina"], c["tamano"]) == (4, 1, 2)
    fechas = [e["fecha"] for e in c["elementos"]]
    assert fechas == sorted(fechas, reverse=True)
    siguiente = http.get(f"{BASE}/servicios-prestados", params=_rango(tamano=2, pagina=2)).json()
    ids = [e["id"] for e in c["elementos"]] + [e["id"] for e in siguiente["elementos"]]
    assert len(set(ids)) == 4
    assert isinstance(c["elementos"][0]["valor"], str)


def test_servicios_prestados_liquidable_false_muestra_los_no_pagados(cliente, datos):
    _, http = cliente
    c = http.get(f"{BASE}/servicios-prestados", params=_rango(liquidable="false")).json()
    assert c["total"] == 1
    assert c["elementos"][0]["motivo_no_liquidable"] == "no_entregada"


# --- /periodos/{id}/liquidacion -----------------------------------------------------


def _fotos(entorno, estado=None):
    with entorno() as db:
        consulta = select(func.count()).select_from(Liquidacion)
        if estado:
            consulta = consulta.where(Liquidacion.estado == estado)
        return db.scalar(consulta)


def test_periodo_abierto_guarda_foto_provisional_y_la_actualiza(cliente, datos, entorno):
    _, http = cliente
    c = http.get(f"{BASE}/periodos/{datos}/liquidacion").json()
    assert c["estado"] == "provisional"
    assert c["total"] == "6880.00"
    assert c["registros"] == 4
    assert set(c["resumen"]) == set(dominio.DIMENSIONES_RESUMEN)
    assert _fotos(entorno, "provisional") == 1

    with entorno() as db, db.begin():
        crear_servicio(db, datos, D1, "120")
    c = http.get(f"{BASE}/periodos/{datos}/liquidacion").json()
    assert c["registros"] == 5
    assert _fotos(entorno, "provisional") == 1  # misma foto, recalculada
    with entorno() as db:
        filas = db.scalar(select(func.count()).select_from(LiquidacionResumen))
        concepto = db.scalars(
            select(LiquidacionResumen).where(LiquidacionResumen.dimension == "concepto")
        ).all()
    assert filas > 0
    assert {r.valor_dimension for r in concepto} == {"dieta", "adicional"}


def test_periodo_aprobado_con_foto_final_no_se_recalcula(cliente, datos, entorno):
    _, http = cliente
    with entorno() as db, db.begin():
        repositorio.guardar_foto(
            db,
            periodo_id=datos,
            estado="final",
            calculada_en=ahora_utc(),
            subtotal=Decimal("1"),
            impuestos=Decimal("0"),
            valor_ajustes=Decimal("0"),
            total=Decimal("1"),
            registros=1,
            ajustes_incluidos=0,
            resumen=[("concepto", "dieta", 1, Decimal("1"))],
        )
        db.execute(
            text("UPDATE periodo SET estado='aprobado' WHERE id=:i"),
            {"i": datos},
        )
    c = http.get(f"{BASE}/periodos/{datos}/liquidacion").json()
    assert c["estado"] == "final"
    assert c["total"] == "1.00"
    assert c["pendientes"] is False
    assert _fotos(entorno, "provisional") == 0


def test_periodo_aprobado_sin_foto_final_calcula_en_vivo_y_no_guarda(cliente, datos, entorno):
    _, http = cliente
    with entorno() as db, db.begin():
        db.execute(
            text("UPDATE periodo SET estado='aprobado' WHERE id=:i"),
            {"i": datos},
        )
    c = http.get(f"{BASE}/periodos/{datos}/liquidacion").json()
    assert c["estado"] == "provisional"
    assert c["pendientes"] is True
    assert c["total"] == "6880.00"
    assert _fotos(entorno) == 0


def test_la_foto_final_no_se_sobrescribe(entorno):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        for total in ("10", "99"):
            repositorio.guardar_foto(
                db,
                periodo_id=pid,
                estado="final",
                calculada_en=ahora_utc(),
                subtotal=Decimal(total),
                impuestos=Decimal("0"),
                valor_ajustes=Decimal("0"),
                total=Decimal(total),
                registros=1,
                ajustes_incluidos=0,
                resumen=[],
                sobrescribir=False,
            )
    with entorno() as db:
        assert db.scalar(select(Liquidacion.total)) == Decimal("10")


def test_periodo_inexistente_da_404(cliente, datos):
    _, http = cliente
    assert http.get(f"{BASE}/periodos/99999/liquidacion").status_code == 404


def test_dimensiones_del_repositorio_coinciden_con_el_dominio():
    assert set(repositorio.COLUMNAS_DIMENSION) == set(dominio.DIMENSIONES_CONSULTA)
