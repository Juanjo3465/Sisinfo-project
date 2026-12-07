"""Lectura segura de celdas Excel (`.xlsx` y `.xls`) [LT 11.4], [API 5], [guía B2 T1].

Lee siempre el valor cacheado de las fórmulas (`data_only=True` en `openpyxl`, valores
evaluados en `xlrd`). Si una celda de un `.xlsx` contiene una fórmula sin valor
cacheado, lanza `FormulaSinValorCacheado` indicando fila y columna (1-based) y el
mensaje para el usuario de [API 5].
"""

from __future__ import annotations

from itertools import zip_longest
from typing import Any, BinaryIO

import openpyxl
import xlrd

from sgda.modulos.archivos.validacion import ArchivoNoValido

_MENSAJE_REABRIR = "Abre el archivo en Excel, guárdalo y vuelve a subirlo."


class FormulaSinValorCacheado(ArchivoNoValido):
    """Una celda contiene una fórmula cuyo valor no fue guardado al generar el archivo."""

    def __init__(self, fila: int, columna: int) -> None:
        self.fila = fila
        self.columna = columna
        super().__init__(
            f"Celda con fórmula sin valor cacheado en fila {fila}, columna {columna}. "
            f"{_MENSAJE_REABRIR}"
        )


def leer_celdas_xlsx(flujo: BinaryIO, *, hoja: str | None = None) -> list[list[Any]]:
    """Lee todas las filas de un `.xlsx` usando `data_only=True` y detecta fórmulas
    sin valor cacheado comparando contra el libro de fórmulas."""
    libro_valores = None
    libro_formulas = None
    try:
        flujo.seek(0)
        try:
            libro_valores = openpyxl.load_workbook(flujo, read_only=True, data_only=True)
            flujo.seek(0)
            libro_formulas = openpyxl.load_workbook(flujo, read_only=True, data_only=False)
        except Exception as error:
            raise ArchivoNoValido("El archivo no es un Excel (.xlsx) válido.") from error

        if hoja is not None:
            if hoja not in libro_valores.sheetnames:
                raise ArchivoNoValido(f"No se encontró la hoja '{hoja}' en el archivo Excel.")
            hoja_valores = libro_valores[hoja]
            hoja_formulas = libro_formulas[hoja]
        else:
            hoja_valores = libro_valores.active
            hoja_formulas = libro_formulas.active

        filas: list[list[Any]] = []
        iter_valores = hoja_valores.iter_rows(values_only=True)
        iter_formulas = hoja_formulas.iter_rows(values_only=True)
        for idx_fila, (fila_val, fila_form) in enumerate(
            zip_longest(iter_valores, iter_formulas, fillvalue=()), start=1
        ):
            fila_salida: list[Any] = []
            for idx_col, (val, form) in enumerate(
                zip_longest(fila_val, fila_form, fillvalue=None), start=1
            ):
                if val is None and isinstance(form, str) and form.startswith("="):
                    raise FormulaSinValorCacheado(fila=idx_fila, columna=idx_col)
                fila_salida.append(val)
            filas.append(fila_salida)
        return filas
    finally:
        if libro_valores is not None:
            libro_valores.close()
        if libro_formulas is not None:
            libro_formulas.close()


def leer_celdas_xls(flujo: BinaryIO, *, hoja: str | None = None) -> list[list[Any]]:
    """Lee todas las filas de un `.xls` con `xlrd`, convirtiendo fechas y booleanos."""
    flujo.seek(0)
    contenido = flujo.read()
    libro = None
    try:
        try:
            libro = xlrd.open_workbook(file_contents=contenido)
        except Exception as error:
            raise ArchivoNoValido("El archivo no es un Excel 97-2003 (.xls) válido.") from error

        if hoja is not None:
            if hoja not in libro.sheet_names():
                raise ArchivoNoValido(f"No se encontró la hoja '{hoja}' en el archivo Excel.")
            hoja_xls = libro.sheet_by_name(hoja)
        else:
            hoja_xls = libro.sheet_by_index(0)

        filas: list[list[Any]] = []
        for idx_fila in range(hoja_xls.nrows):
            fila_salida: list[Any] = []
            for idx_col in range(hoja_xls.ncols):
                celda = hoja_xls.cell(idx_fila, idx_col)
                fila_salida.append(_convertir_celda_xls(celda, libro.datemode))
            filas.append(fila_salida)
        return filas
    finally:
        if libro is not None:
            libro.release_resources()


def _convertir_celda_xls(celda: xlrd.sheet.Cell, datemode: int) -> Any:
    if celda.ctype == xlrd.XL_CELL_EMPTY:
        return None
    if celda.ctype == xlrd.XL_CELL_DATE:
        return xlrd.xldate_as_datetime(celda.value, datemode)
    if celda.ctype == xlrd.XL_CELL_BOOLEAN:
        return bool(celda.value)
    return celda.value


def leer_celdas_excel(flujo: BinaryIO, tipo: str, *, hoja: str | None = None) -> list[list[Any]]:
    """Despacha la lectura segura de celdas según `tipo` (`'xlsx'` o `'xls'`)."""
    if tipo == "xlsx":
        return leer_celdas_xlsx(flujo, hoja=hoja)
    if tipo == "xls":
        return leer_celdas_xls(flujo, hoja=hoja)
    raise ValueError(f"Tipo de Excel no soportado: {tipo!r}")


__all__ = [
    "FormulaSinValorCacheado",
    "leer_celdas_excel",
    "leer_celdas_xls",
    "leer_celdas_xlsx",
]
