"""Puertos de `liquidacion` hacia `cierre` (P9) [guía P10 sección 6].

`liquidacion` (nivel 7) consulta datos de `cierre` (nivel 6). Por defecto usa los servicios
reales de `cierre`, y expone `registrar_fuente_cierre` / `registrar_fuente_resoluciones` para
que las pruebas unitarias puedan inyectar dobles.

Hoy hay dos puertos:

- **Ajustes de solo valor** (P9, `cierre`; S-26, CL-03): los ajustes `accion='valor'` no crean
  `servicio_prestado`, se suman aparte y entran al total.
- **Resolución de novedades** (P9, `cierre`; CL-04): decide si una dieta, observación o petición
  `no_entregada` se paga.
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
