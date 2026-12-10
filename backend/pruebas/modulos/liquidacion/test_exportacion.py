"""Libros Excel de `liquidacion` (sin base de datos) [guía P10 T4], [LT 11.4]."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sgda.modulos.liquidacion import exportacion


def _datos(**extra):
    base = {
        "titulo": "Factura de liquidación",
        "desde": date(2026, 3, 1),
        "hasta": date(2026, 3, 3),
        "total": Decimal("123.00"),
        "valor_ajustes": Decimal("-10.5"),
        "lineas": [
            {
                "concepto": "dieta",
                "producto_id": 1,
                "producto": "BLANDA",
                "franja": "Desayuno",
                "valor_unitario": Decimal("100.5"),
                "porcentaje": Decimal("0"),
                "cantidad": 2,
                "valor": Decimal("201"),
                "impuesto": Decimal("0"),
            },
            {
                "concepto": "menu_medico",
                "producto_id": 2,
                "producto": '=HYPERLINK("http://x","a")',
                "franja": "Almuerzo",
                "valor_unitario": Decimal("50"),
                "porcentaje": Decimal("8"),
                "cantidad": 3,
                "valor": Decimal("150"),
                "impuesto": Decimal("12"),
            },
        ],
        "matriz": [
            {
                "concepto": "dieta",
                "producto_id": 1,
                "franja_id": 1,
                "fecha": date(2026, 3, 1),
                "cantidad": 2,
            },
            {
                "concepto": "dieta",
                "producto_id": 1,
                "franja_id": 1,
                "fecha": date(2026, 3, 3),
                "cantidad": 5,
            },
        ],
        "etiquetas": {"producto": {1: "BLANDA"}, "franja": {1: "Desayuno"}},
    }
    base.update(extra)
    return base


def _celdas(hoja):
    return {c.coordinate: c for fila in hoja.iter_rows() for c in fila if c.value is not None}


def test_factura_tiene_secciones_y_formulas_del_sistema():
    hoja = exportacion.libro_factura(_datos()).active
    celdas = _celdas(hoja)
    textos = [c.value for c in celdas.values() if c.data_type == "s"]
    assert "DIETAS DE PACIENTES" in textos
    assert "MENÚS DE RESIDENTES E INTERNOS" in textos
    formulas = [c.value for c in celdas.values() if c.data_type == "f"]
    assert any(f.startswith("=SUM(D") for f in formulas)
    assert any(f.startswith("=ROUND(") and f.endswith(",0)") for f in formulas)
    assert "=B6*C6" in formulas  # total de línea = unitario × cantidad


def test_factura_no_trata_texto_de_datos_como_formula():
    hoja = exportacion.libro_factura(_datos()).active
    peligrosas = [c for c in _celdas(hoja).values() if "HYPERLINK" in str(c.value)]
    assert peligrosas and all(c.data_type == "s" for c in peligrosas)


def test_factura_incluye_ajustes_y_total_de_control_sin_perder_decimales():
    hoja = exportacion.libro_factura(_datos()).active
    valores = {c.value for c in _celdas(hoja).values() if c.data_type == "n"}
    assert Decimal("-10.5") in valores or -10.5 in valores
    assert Decimal("123.00") in valores or 123 in valores


def test_factura_sin_lineas_no_falla():
    hoja = exportacion.libro_factura(_datos(lineas=[])).active
    formulas = [c.value for c in _celdas(hoja).values() if c.data_type == "f"]
    assert "=0" in formulas


def test_matriz_una_columna_por_dia_con_totales_por_formula():
    hoja = exportacion.libro_matriz(_datos()).active
    celdas = _celdas(hoja)
    assert [celdas[f"{c}1"].value for c in "DEF"] == ["01/03", "02/03", "03/03"]
    assert [celdas[f"{c}2"].value for c in "DEF"] == [2, 0, 5]
    assert celdas["G2"].value == "=SUM(D2:F2)"
    assert celdas["D3"].value == "=SUM(D2:D2)" and celdas["G3"].value == "=SUM(G2:G2)"


def test_matriz_vacia_no_falla():
    hoja = exportacion.libro_matriz(_datos(matriz=[])).active
    assert hoja["A2"].value == "TOTAL"


def test_construir_rechaza_plantilla_desconocida():
    import pytest

    with pytest.raises(ValueError):
        exportacion.construir("otra", _datos())
