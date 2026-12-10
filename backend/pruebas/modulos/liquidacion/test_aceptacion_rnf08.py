"""Prueba de aceptación RNF-08: la liquidación coincide al 100 % con el cálculo manual
[MD 2.10], [API 13], [guía P10 D4].

Datos: `muestras/factura_octubre_sintetica.json` (precios de MD 2.10, cantidades inventadas,
sin datos personales). El **oráculo** calcula con fracciones exactas (`fractions.Fraction`),
sin `Decimal` ni código de `liquidacion`, siguiendo la regla documentada: 5 decimales por fila
(`ROUND_HALF_UP`), suma exacta, y redondeo a pesos una sola vez al final.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from fractions import Fraction
from math import floor
from pathlib import Path

import pytest

from sgda.modulos.liquidacion import dominio, exportacion, puertos, servicio

from .conftest import crear_periodo, crear_servicio

MUESTRA = json.loads(
    (Path(__file__).parent / "muestras" / "factura_octubre_sintetica.json").read_text("utf-8")
)
ESCALA = 100_000
SUBCATEGORIA = {
    "dieta": "hospitalizacion",
    "menu_medico": "comida_medico",
    "adicional": "dieta_adicional",
}
DIAS = (date(2026, 10, 5), date(2026, 10, 15), date(2026, 10, 25))

# Valores esperados, obtenidos con el oráculo de fracciones exactas de más abajo.
SUBTOTAL = Decimal("112043485.65855")
IMPUESTOS = Decimal("734814.18804")
AJUSTES = Decimal("-116667.17000")
TOTAL = Decimal("112661633")


def _mitad_arriba(x: Fraction, escala: int = 1) -> Fraction:
    return Fraction(floor(x * escala + Fraction(1, 2)), escala)


def _filas():
    """Cada línea de la factura se reparte en 3 filas (3 días), como pasaría en el sistema."""
    for linea in MUESTRA["lineas"]:
        n = linea["cantidad"]
        for dia, cantidad in zip(DIAS, (n // 3, n // 3, n - 2 * (n // 3)), strict=True):
            yield linea, dia, cantidad


def _oraculo():
    subtotal = impuestos = Fraction(0)
    for linea, _, cantidad in _filas():
        valor = _mitad_arriba(Fraction(linea["valor_unitario"]) * cantidad, ESCALA)
        subtotal += valor
        impuestos += _mitad_arriba(valor * Fraction(linea["impuesto"]) / 100, ESCALA)
    ajustes = sum(Fraction(a) for a in MUESTRA["ajustes"])
    return subtotal, impuestos, ajustes, _mitad_arriba(subtotal + impuestos + ajustes)


def test_el_oraculo_independiente_da_el_calculo_manual():
    subtotal, impuestos, ajustes, total = _oraculo()
    assert Decimal(subtotal.numerator) / Decimal(subtotal.denominator) == SUBTOTAL
    assert Decimal(impuestos.numerator) / Decimal(impuestos.denominator) == IMPUESTOS
    assert Decimal(ajustes.numerator) / Decimal(ajustes.denominator) == AJUSTES
    assert Decimal(total.numerator) == TOTAL


def test_el_dominio_coincide_con_el_oraculo_sin_float():
    lineas = [
        dominio.calcular_linea(cantidad, Decimal(li["valor_unitario"]), Decimal(li["impuesto"]))
        for li, _, cantidad in _filas()
    ]
    ajustes = sum((Decimal(a) for a in MUESTRA["ajustes"]), Decimal(0))
    totales = dominio.calcular_totales(lineas, ajustes)
    assert (totales.subtotal, totales.impuestos) == (SUBTOTAL, IMPUESTOS)
    assert totales.valor_ajustes == AJUSTES
    assert totales.total == TOTAL


@pytest.fixture
def periodo_de_octubre(entorno, monkeypatch):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 10, 1), date(2026, 10, 31), nombre="Octubre 2026")
        for linea, dia, cantidad in _filas():
            if cantidad == 0:
                continue
            crear_servicio(
                db,
                pid,
                dia,
                valor_unitario=linea["valor_unitario"],
                cantidad=cantidad,
                impuesto=linea["impuesto"],
                concepto=linea["concepto"],
                subcategoria=SUBCATEGORIA[linea["concepto"]],
                menu_dieta_id=linea["producto_id"],
                franja_id=linea["franja_id"],
                area_id=None,
                servicio_id=None,
            )
    ajustes = sum((Decimal(a) for a in MUESTRA["ajustes"]), Decimal(0))
    monkeypatch.setattr(puertos, "_fuente_ajustes", lambda db, d, h: (ajustes, 2))
    return pid


def test_la_api_de_rango_da_el_total_exacto(cliente, periodo_de_octubre):
    _, http = cliente
    r = http.get("/api/v1/liquidacion", params={"desde": "2026-10-01", "hasta": "2026-10-31"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert Decimal(c["subtotal"]) == SUBTOTAL
    assert Decimal(c["impuestos"]) == IMPUESTOS
    assert Decimal(c["valor_ajustes"]) == AJUSTES
    assert Decimal(c["total"]) == TOTAL


def test_la_foto_del_periodo_da_el_mismo_total(cliente, periodo_de_octubre):
    _, http = cliente
    c = http.get(f"/api/v1/periodos/{periodo_de_octubre}/liquidacion").json()
    assert Decimal(c["total"]) == TOTAL
    assert Decimal(c["subtotal"]) == SUBTOTAL


def test_la_factura_exportada_trae_las_mismas_cifras(entorno, periodo_de_octubre):
    with entorno() as db:
        datos = servicio.datos_exportacion(
            db, date(2026, 10, 1), date(2026, 10, 31), periodo_id=periodo_de_octubre
        )
    assert datos["total"] == TOTAL
    # Una línea por (producto, franja, precio): las 7 de la muestra, con su cantidad completa.
    cantidades = sorted(li["cantidad"] for li in datos["lineas"])
    assert cantidades == sorted(li["cantidad"] for li in MUESTRA["lineas"])
    assert sum(li["valor"] for li in datos["lineas"]) == SUBTOTAL
    assert sum(li["impuesto"] for li in datos["lineas"]) == IMPUESTOS

    datos["titulo"] = "Factura"
    hoja = exportacion.libro_factura(datos).active
    control = [c for fila in hoja.iter_rows() for c in fila if c.value == TOTAL]
    assert control, "falta la celda de control con el total del sistema"
