"""Pruebas unitarias de `archivos.excel` [LT 11.4], [API 5], [guía B2 T1]."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from sgda.modulos.archivos import excel, servicio
from sgda.modulos.archivos.validacion import ArchivoNoValido

DATOS = Path(__file__).parent / "datos"


def _xlsx_bytes(con_formula_sin_cache: bool = False) -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["cama", "total"])
    hoja.append(["101", 42])
    if con_formula_sin_cache:
        hoja["B2"] = "=20+22"
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _xlsx_con_formula_cacheada() -> bytes:
    # openpyxl escribe <f>...</f> sin <v>...</v>; inyectamos <v>42</v> en sheet1.xml
    # para simular un archivo guardado por Excel con valor cacheado.
    crudo = _xlsx_bytes(con_formula_sin_cache=True)
    entrada = io.BytesIO(crudo)
    salida = io.BytesIO()
    with zipfile.ZipFile(entrada, "r") as zin, zipfile.ZipFile(salida, "w") as zout:
        for item in zin.infolist():
            datos = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                datos = datos.replace(b"<f>20+22</f>", b"<f>20+22</f><v>42</v>")
            zout.writestr(item, datos)
    return salida.getvalue()


def test_leer_celdas_xlsx_valores_normales():
    filas = excel.leer_celdas_excel(io.BytesIO(_xlsx_bytes()), "xlsx")
    assert filas == [["cama", "total"], ["101", 42]]


def test_leer_celdas_xlsx_formula_con_valor_cacheado():
    filas = excel.leer_celdas_xlsx(io.BytesIO(_xlsx_con_formula_cacheada()))
    assert filas == [["cama", "total"], ["101", 42]]


def test_leer_celdas_xlsx_formula_sin_cache_da_error_con_fila_y_columna():
    with pytest.raises(excel.FormulaSinValorCacheado) as exc_info:
        excel.leer_celdas_xlsx(io.BytesIO(_xlsx_bytes(con_formula_sin_cache=True)))

    error = exc_info.value
    assert error.fila == 2
    assert error.columna == 2
    assert "fila 2" in error.mensaje
    assert "columna 2" in error.mensaje
    assert "Abre el archivo en Excel, guárdalo y vuelve a subirlo" in error.mensaje


def test_leer_celdas_xls_funciona():
    contenido = (DATOS / "minimo.xls").read_bytes()
    filas = excel.leer_celdas_excel(io.BytesIO(contenido), "xls")
    assert len(filas) >= 1


def test_leer_celdas_excel_rechaza_tipo_desconocido():
    with pytest.raises(ValueError, match="no soportado"):
        excel.leer_celdas_excel(io.BytesIO(b"a,b\n"), "csv")


def test_leer_celdas_xlsx_invalido_lanza_archivo_no_valido():
    with pytest.raises(ArchivoNoValido):
        excel.leer_celdas_xlsx(io.BytesIO(b"no es un xlsx"))


def test_leer_celdas_xls_invalido_lanza_archivo_no_valido():
    with pytest.raises(ArchivoNoValido):
        excel.leer_celdas_xls(io.BytesIO(b"no es un xls"))


def test_helpers_exportados_desde_servicio():
    assert servicio.FormulaSinValorCacheado is excel.FormulaSinValorCacheado
    assert servicio.leer_celdas_excel is excel.leer_celdas_excel
    assert servicio.leer_celdas_xlsx is excel.leer_celdas_xlsx
    assert servicio.leer_celdas_xls is excel.leer_celdas_xls
