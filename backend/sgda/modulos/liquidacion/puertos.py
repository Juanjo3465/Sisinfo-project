"""Puertos de `liquidacion` hacia paquetes que escribe otra persona [guía P10 sección 6].

`liquidacion` (nivel 7) consulta datos que viven en módulos de niveles inferiores. Mientras uno
de ellos no esté en `main`, su fuente se registra aquí y, si nadie la registró, el puerto
responde con un valor neutro. Cuando el paquete llega, registra su función desde su propio
`manejadores.py` o `resumen.py` y `liquidacion` no cambia.

Hoy hay un puerto:

- **Ajustes de solo valor** (P9, `cierre`; S-26, CL-03): los ajustes `accion='valor'` no crean
  `servicio_prestado`, se suman aparte y entran al total. Sin P9, no hay ajustes.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from sgda.modulos.liquidacion.dominio import CERO

# (db, desde, hasta) -> (suma de ajustes de solo valor con signo, cuántos ajustes)
FuenteAjustes = Callable[[Session, date, date], tuple[Decimal, int]]

_fuente_ajustes: FuenteAjustes | None = None


def registrar_fuente_cierre(ajustes_de_valor: FuenteAjustes) -> None:
    """P9 registra cómo se leen los ajustes de solo valor de un rango de fechas."""
    global _fuente_ajustes
    _fuente_ajustes = ajustes_de_valor


def ajustes_de_valor(db: Session, desde: date, hasta: date) -> tuple[Decimal, int]:
    """Suma con signo de los ajustes de solo valor del rango y cuántos son; `(0, 0)` si P9 aún
    no registró su fuente."""
    if _fuente_ajustes is None:
        return CERO, 0
    return _fuente_ajustes(db, desde, hasta)
