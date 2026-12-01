"""Pruebas de exportación segura [LT 11.4], [guía B1 T17]."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from sgda.core.exportacion import (
    csv_desde_filas,
    escribir_formula,
    libro_desde_filas,
    valor_csv,
)


def _releer(libro) -> openpyxl.worksheet.worksheet.Worksheet:
    buffer = io.BytesIO()
    libro.save(buffer)
    buffer.seek(0)
    return openpyxl.load_workbook(buffer).active  # sin data_only: se ve la fórmula real


# --- XLSX -----------------------------------------------------------------------


def test_hyperlink_de_usuario_queda_texto():
    libro = libro_desde_filas(["nombre"], [['=HYPERLINK("http://x","clic")']])
    hoja = _releer(libro)
    celda = hoja.cell(row=2, column=1)
    assert celda.data_type == "s"  # texto, NO fórmula
    assert celda.value == '=HYPERLINK("http://x","clic")'


def test_formula_del_sistema_queda_formula():
    libro = openpyxl.Workbook()
    escribir_formula(libro.active, 2, 1, "=SUM(A1:A1)")
    celda = _releer(libro).cell(row=2, column=1)
    assert celda.data_type == "f"
    assert celda.value == "=SUM(A1:A1)"


def test_cabeceras_tambien_se_escapan():
    hoja = _releer(libro_desde_filas(["=HACK()"], [["ok"]]))
    assert hoja.cell(row=1, column=1).data_type == "s"
    assert hoja.cell(row=1, column=1).value == "=HACK()"


def test_numero_negativo_real_no_se_altera():
    hoja = _releer(libro_desde_filas(["n"], [[-5]]))
    celda = hoja.cell(row=2, column=1)
    assert celda.value == -5  # número, no texto "'-5"
    assert celda.data_type == "n"


def test_none_queda_vacio():
    hoja = _releer(libro_desde_filas(["x"], [[None]]))
    assert hoja.cell(row=2, column=1).value in ("", None)


# --- CSV ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("-2+3", "'-2+3"),
        ("=1+1", "'=1+1"),
        (" =1+1", "' =1+1"),  # con espacio inicial
        ("@cmd", "'@cmd"),
        ("+49", "'+49"),
        ("normal", "normal"),
    ],
)
def test_valor_csv_escapa_texto_peligroso(entrada, esperado):
    assert valor_csv(entrada) == esperado


def test_valor_csv_conserva_numeros_y_fechas_y_none():
    assert valor_csv(-5) == "-5"  # número real: no se escapa
    assert valor_csv(Decimal("1.50")) == "1.50"
    assert valor_csv(date(2026, 11, 8)) == "2026-11-08"
    assert valor_csv(None) == ""


def test_csv_utf8sig_escape_y_salto_en_celda():
    datos = csv_desde_filas(["=col"], [["José\nsalto"], ["=mal"]])
    assert datos.startswith(b"\xef\xbb\xbf")  # BOM utf-8-sig para Excel
    texto = datos.decode("utf-8-sig")
    assert "'=col" in texto  # la cabecera también se escapa
    assert "'=mal" in texto
    assert '"José\nsalto"' in texto  # salto de línea entre comillas, tilde intacta
