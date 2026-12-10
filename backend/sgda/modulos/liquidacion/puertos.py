"""Puertos de `liquidacion` hacia paquetes que escribe otra persona [guía P10 sección 6].

`liquidacion` (nivel 7) consulta datos que viven en módulos de niveles inferiores. Mientras uno
de ellos no esté en `main`, su fuente se registra aquí y, si nadie la registró, el puerto
responde con un valor neutro. Cuando el paquete llega, registra su función desde su propio
`manejadores.py` o `resumen.py` y `liquidacion` no cambia.

Hoy hay dos puertos:

- **Ajustes de solo valor** (P9, `cierre`; S-26, CL-03): los ajustes `accion='valor'` no crean
  `servicio_prestado`, se suman aparte y entran al total. Sin P9, no hay ajustes.
- **Resolución de novedades** (P9, `cierre`; CL-04): decide si una dieta, observación o petición
  `no_entregada` se paga. Sin P9 nada está resuelto y lo `no_entregada` queda sin liquidar.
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


# (db, clase, registro_id) -> 'resuelta_se_paga' | 'resuelta_no_se_paga' | None.
# `clase` es 'dieta', 'observacion' o 'peticion'.
FuenteResoluciones = Callable[[Session, str, int], str | None]

_fuente_resoluciones: FuenteResoluciones | None = None


def registrar_fuente_resoluciones(resolucion_de_registro: FuenteResoluciones) -> None:
    """P9 registra cómo se consulta la resolución de la novedad `no_entregada` de un registro."""
    global _fuente_resoluciones
    _fuente_resoluciones = resolucion_de_registro


def resolucion_de_registro(db: Session, clase: str, registro_id: int) -> str | None:
    """Resolución de la novedad `no_entregada` del registro, o `None` si no hay (o no hay P9)."""
    if _fuente_resoluciones is None:
        return None
    return _fuente_resoluciones(db, clase, registro_id)
