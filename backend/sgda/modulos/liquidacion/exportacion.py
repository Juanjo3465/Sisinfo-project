"""Libros Excel de la liquidación: plantillas `factura` y `matriz` [API 13], [LT 11.4].

Aquí solo se arma el libro a partir de datos ya calculados (sin base de datos). Reglas:

- Todo texto pasa por `escribir_texto` (anti-inyección); solo los subtotales y totales que
  calcula el sistema se escriben con `escribir_formula`.
- Nunca hay datos de pacientes: solo conceptos, productos, franjas, cantidades y valores.
- La fórmula del total usa `ROUND(..., 0)` de Excel, que redondea la mitad hacia arriba igual
  que `ROUND_HALF_UP`. Se añade además una celda de **control** con el total del sistema
  (`Decimal` exacto) para comparar a simple vista.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Final

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from sgda.core.exportacion import escribir_formula, escribir_texto

PLANTILLAS: Final = ("factura", "matriz")

_SECCIONES: Final = (
    ("dieta", "DIETAS DE PACIENTES"),
    ("menu_medico", "MENÚS DE RESIDENTES E INTERNOS"),
    ("adicional", "ADICIONALES"),
)
_ORDEN_CONCEPTO: Final = {concepto: i for i, (concepto, _) in enumerate(_SECCIONES)}


def _numero(hoja: Worksheet, fila: int, columna: int, valor: Decimal | int) -> None:
    """Número real del sistema (no texto de usuario). `Decimal` se conserva tal cual."""
    hoja.cell(row=fila, column=columna).value = valor


def _descripcion(linea: dict[str, Any]) -> str:
    producto = linea.get("producto") or f"Ítem {linea['producto_id']}"
    franja = linea.get("franja")
    return f"{producto} ({franja})" if franja else str(producto)


def libro_factura(datos: dict[str, Any]) -> Workbook:
    """Factura por secciones: dietas, residentes (con impuesto), adicionales, ajustes y total."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Factura"
    escribir_texto(hoja, 1, 1, datos["titulo"])
    escribir_texto(hoja, 2, 1, f"Del {datos['desde'].isoformat()} al {datos['hasta'].isoformat()}")
    for columna, texto in enumerate(
        ("Descripción", "Valor unitario", "Cantidad", "Total", "% Impuesto", "Impuesto"), start=1
    ):
        escribir_texto(hoja, 4, columna, texto)

    fila = 5
    filas_subtotal: list[int] = []
    for concepto, nombre_seccion in _SECCIONES:
        lineas = [li for li in datos["lineas"] if li["concepto"] == concepto]
        if not lineas:
            continue
        escribir_texto(hoja, fila, 1, nombre_seccion)
        fila += 1
        primera = fila
        for linea in lineas:
            escribir_texto(hoja, fila, 1, _descripcion(linea))
            _numero(hoja, fila, 2, linea["valor_unitario"])
            _numero(hoja, fila, 3, linea["cantidad"])
            escribir_formula(hoja, fila, 4, f"B{fila}*C{fila}")
            _numero(hoja, fila, 5, linea["porcentaje"])
            _numero(hoja, fila, 6, linea["impuesto"])  # suma de los impuestos guardados
            fila += 1
        escribir_texto(hoja, fila, 1, f"Subtotal {nombre_seccion.lower()}")
        escribir_formula(hoja, fila, 4, f"SUM(D{primera}:D{fila - 1})")
        escribir_formula(hoja, fila, 6, f"SUM(F{primera}:F{fila - 1})")
        filas_subtotal.append(fila)
        fila += 2

    def suma(col: str) -> str:
        return "+".join(f"{col}{f}" for f in filas_subtotal) or "0"

    escribir_texto(hoja, fila, 1, "Subtotal")
    escribir_formula(hoja, fila, 4, suma("D"))
    fila_subtotal = fila
    fila += 1
    escribir_texto(hoja, fila, 1, "Impuestos")
    escribir_formula(hoja, fila, 4, suma("F"))
    fila_impuestos = fila
    fila += 1
    escribir_texto(hoja, fila, 1, "Ajustes de valor")
    _numero(hoja, fila, 4, datos["valor_ajustes"])
    fila_ajustes = fila
    fila += 1
    escribir_texto(hoja, fila, 1, "TOTAL FACTURA")
    escribir_formula(hoja, fila, 4, f"ROUND(D{fila_subtotal}+D{fila_impuestos}+D{fila_ajustes},0)")
    fila += 1
    escribir_texto(hoja, fila, 1, "Total del sistema (control)")
    _numero(hoja, fila, 4, datos["total"])
    hoja.column_dimensions["A"].width = 52
    for columna in "BCDEF":
        hoja.column_dimensions[columna].width = 18
    return libro


def libro_matriz(datos: dict[str, Any]) -> Workbook:
    """Matriz días × (dieta y tiempo de comida), con cantidades y totales por fila y columna."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Matriz"
    dias: list[date] = []
    dia = datos["desde"]
    while dia <= datos["hasta"]:
        dias.append(dia)
        dia += timedelta(days=1)

    por_celda: dict[tuple[str, int, int | None], dict[date, int]] = {}
    for registro in datos["matriz"]:
        clave = (registro["concepto"], registro["producto_id"], registro["franja_id"])
        por_celda.setdefault(clave, {})[registro["fecha"]] = registro["cantidad"]
    etiquetas = datos["etiquetas"]
    claves = sorted(
        por_celda,
        key=lambda k: (
            _ORDEN_CONCEPTO.get(k[0], 99),
            etiquetas["producto"].get(k[1]) or "",
            k[2] or 0,
        ),
    )

    primera_dia = 4
    ultima_dia = primera_dia + len(dias) - 1
    columna_total = ultima_dia + 1
    for columna, texto in enumerate(("Concepto", "Dieta o menú", "Tiempo de comida"), start=1):
        escribir_texto(hoja, 1, columna, texto)
    for desplazamiento, dia in enumerate(dias):
        escribir_texto(hoja, 1, primera_dia + desplazamiento, dia.strftime("%d/%m"))
    escribir_texto(hoja, 1, columna_total, "Total")

    nombres_seccion = dict(_SECCIONES)
    fila = 2
    for concepto, producto_id, franja_id in claves:
        escribir_texto(hoja, fila, 1, nombres_seccion.get(concepto, concepto))
        escribir_texto(
            hoja, fila, 2, etiquetas["producto"].get(producto_id) or f"Ítem {producto_id}"
        )
        escribir_texto(hoja, fila, 3, etiquetas["franja"].get(franja_id) or "")
        cantidades = por_celda[(concepto, producto_id, franja_id)]
        for desplazamiento, dia in enumerate(dias):
            _numero(hoja, fila, primera_dia + desplazamiento, cantidades.get(dia, 0))
        escribir_formula(
            hoja,
            fila,
            columna_total,
            f"SUM({get_column_letter(primera_dia)}{fila}:{get_column_letter(ultima_dia)}{fila})",
        )
        fila += 1

    escribir_texto(hoja, fila, 1, "TOTAL")
    for columna in range(primera_dia, columna_total + 1):
        letra = get_column_letter(columna)
        escribir_formula(hoja, fila, columna, f"SUM({letra}2:{letra}{fila - 1})" if claves else "0")
    hoja.column_dimensions["A"].width = 32
    hoja.column_dimensions["B"].width = 34
    hoja.column_dimensions["C"].width = 20
    return libro


def construir(plantilla: str, datos: dict[str, Any]) -> Workbook:
    if plantilla == "factura":
        return libro_factura(datos)
    if plantilla == "matriz":
        return libro_matriz(datos)
    raise ValueError(f"plantilla desconocida: {plantilla!r}")
