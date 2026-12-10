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

from sgda.modulos.cierre import servicio as cierre_servicio

# (db, desde, hasta) -> (suma de ajustes de solo valor con signo, cuántos ajustes)
FuenteAjustes = Callable[[Session, date, date], tuple[Decimal, int]]

_fuente_ajustes: FuenteAjustes | None = None


def registrar_fuente_cierre(ajustes_de_valor: FuenteAjustes | None) -> None:
    """Inyecta un doble en pruebas; `None` vuelve al servicio real de `cierre` (P9)."""
    global _fuente_ajustes
    _fuente_ajustes = ajustes_de_valor


def ajustes_de_valor(db: Session, desde: date, hasta: date) -> tuple[Decimal, int]:
    """Suma con signo de los ajustes de solo valor del rango y cuántos son (S-26, CL-03)."""
    fuente = _fuente_ajustes or cierre_servicio.ajustes_de_valor_en_rango
    return fuente(db, desde, hasta)


# (db, clase, registro_id) -> 'resuelta_se_paga' | 'resuelta_no_se_paga' | None.
# `clase` es 'dieta', 'observacion' o 'peticion'.
FuenteResoluciones = Callable[[Session, str, int], str | None]

_fuente_resoluciones: FuenteResoluciones | None = None


def registrar_fuente_resoluciones(resolucion_de_registro: FuenteResoluciones | None) -> None:
    """Inyecta un doble en pruebas; `None` vuelve al servicio real de `cierre` (P9)."""
    global _fuente_resoluciones
    _fuente_resoluciones = resolucion_de_registro


def resolucion_de_registro(db: Session, clase: str, registro_id: int) -> str | None:
    """Resolución de la novedad `no_entregada` del registro, o `None` si no hay (CL-04)."""
    fuente = _fuente_resoluciones or cierre_servicio.resolucion_de_registro
    return fuente(db, clase, registro_id)
