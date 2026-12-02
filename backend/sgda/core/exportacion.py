"""Exportación segura a CSV y XLSX [LT 11.4], [API 1.8], [guía B1 T17].

Amenaza que se cubre: **inyección de fórmulas** (CSV/Excel injection). Un usuario
escribe `=HYPERLINK(...)` en un nombre u observación; quien abre el archivo ejecuta
la fórmula. Por eso **todo texto de usuario** se escribe como texto, nunca como
fórmula:

- En XLSX basta `data_type = "s"` (la celda queda como texto, no se evalúa).
- En CSV se antepone `'` a los prefijos peligrosos (`=`, `+`, `-`, `@`, tab, CR, LF),
  incluso con espacios o tabs iniciales (`" =1+1"`).

Las **fórmulas del sistema** (subtotales, totales) se escriben con `escribir_formula`,
que SOLO debe recibir texto generado por el código, nunca un valor del usuario. No
existe una bandera `permitir_formulas` genérica.

Decisión: los signos **fullwidth** (`＝`, `＋`…) NO se escapan: Excel no los interpreta
como inicio de fórmula. Si en el futuro algún lector los tradujera, se añaden aquí.

B1 solo trae las funciones y sus pruebas. El endpoint `…/exportar`, el límite de
5.000 filas, el trabajo de exportaciones grandes y la acción `exportar` en la bitácora
son de P11 (API 1.2, 1.8).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

_PELIGROSOS = frozenset({"=", "+", "-", "@"})
_CONTROL_INICIAL = ("\t", "\r", "\n")

# Tipos que conservan su tipo/formato (no son texto de usuario): no se escapan.
_NUMERICOS = (int, float, Decimal)
_FECHAS = (date, datetime)


def _peligroso(texto: str) -> bool:
    if not texto:
        return False
    if texto[0] in _CONTROL_INICIAL:
        return True
    despojado = texto.lstrip(" \t")
    return bool(despojado) and despojado[0] in _PELIGROSOS


def _escapar(texto: str) -> str:
    """Antepone `'` si el texto podría interpretarse como fórmula."""
    return "'" + texto if _peligroso(texto) else texto


def valor_csv(valor: Any) -> str:
    """Convierte un valor a la cadena a escribir en CSV. Los números y fechas reales
    conservan su formato (un `-5` numérico no se altera); solo el **texto** de usuario
    pasa por el escape (un `"-5"` de texto sí)."""
    if valor is None:
        return ""
    if isinstance(valor, bool):  # antes que int: se escribe como texto
        return "Sí" if valor else "No"
    if isinstance(valor, _NUMERICOS):
        return str(valor)
    if isinstance(valor, _FECHAS):
        return valor.isoformat()
    return _escapar(str(valor))


def escribir_texto(hoja: Worksheet, fila: int, columna: int, valor: Any) -> None:
    """Escribe un valor como **texto** en una celda XLSX (`data_type = "s"`): aunque
    sea `=HYPERLINK(...)`, no se evalúa. `fila`/`columna` son 1-based."""
    celda = hoja.cell(row=fila, column=columna)
    celda.value = "" if valor is None else str(valor)
    celda.data_type = "s"  # fuerza texto DESPUÉS de asignar el valor


def escribir_formula(hoja: Worksheet, fila: int, columna: int, formula: str) -> None:
    """Escribe una **fórmula del sistema** (subtotal, total). Solo debe recibir texto
    generado por el código, NUNCA un valor del usuario."""
    celda = hoja.cell(row=fila, column=columna)
    celda.value = formula if formula.startswith("=") else "=" + formula
    celda.data_type = "f"


def _es_valor_tipado(valor: Any) -> bool:
    # bool se trata como texto (Sí/No); los demás numéricos/fechas conservan su tipo.
    return not isinstance(valor, bool) and isinstance(valor, _NUMERICOS + _FECHAS)


def libro_desde_filas(columnas: Sequence[str], filas: Iterable[Sequence[Any]]) -> Workbook:
    """Arma un XLSX: cabeceras y todo texto por `escribir_texto` (seguro); los números
    y fechas reales conservan su tipo. Para exportaciones grandes (P11), el mismo
    criterio de tipo sirve en modo `write_only` de openpyxl; esta función usa el modo
    normal (bien para hasta ~5.000 filas)."""
    libro = Workbook()
    hoja = libro.active
    for col, nombre in enumerate(columnas, start=1):
        escribir_texto(hoja, 1, col, nombre)  # las cabeceras también se escapan
    for i, fila in enumerate(filas, start=2):
        for col, valor in enumerate(fila, start=1):
            if valor is None:
                escribir_texto(hoja, i, col, "")
            elif _es_valor_tipado(valor):
                hoja.cell(row=i, column=col).value = valor  # número/fecha nativo
            else:
                escribir_texto(hoja, i, col, valor_para_texto(valor))
    return libro


def valor_para_texto(valor: Any) -> str:
    """Texto a mostrar de un valor que se escribe como texto (bool -> Sí/No)."""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    return str(valor)


def csv_desde_filas(columnas: Sequence[str], filas: Iterable[Sequence[Any]]) -> bytes:
    """Arma un CSV con `csv.writer` (comillas y saltos de línea bien escapados) y
    `utf-8-sig` (para que Excel lea las tildes). Cada celda —cabeceras incluidas—
    pasa por `valor_csv`."""
    buffer = io.StringIO(newline="")
    escritor = csv.writer(buffer)
    escritor.writerow([valor_csv(c) for c in columnas])
    for fila in filas:
        escritor.writerow([valor_csv(v) for v in fila])
    return buffer.getvalue().encode("utf-8-sig")


__all__ = [
    "csv_desde_filas",
    "escribir_formula",
    "escribir_texto",
    "libro_desde_filas",
    "valor_csv",
]
