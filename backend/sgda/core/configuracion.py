"""Lectura de parámetros del sistema [guía B1 T15].

Versión mínima que necesita `acceso` (T9): `valor(db, clave)` con conversión por
tipo, sin caché en memoria. El endpoint `/configuracion` y el PATCH los añade T15.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.modelos import ParametroSistema


def valor(db: Session, clave: str, defecto: Any = None) -> Any:
    """Valor del parámetro, convertido por su `tipo` (entero/texto). Sin caché."""
    fila = db.execute(
        select(ParametroSistema.valor, ParametroSistema.tipo).where(ParametroSistema.clave == clave)
    ).first()
    if fila is None:
        return defecto
    crudo, tipo = fila
    return int(crudo) if tipo == "entero" else crudo
