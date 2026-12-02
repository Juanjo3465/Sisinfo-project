"""Gancho de bitácora para `core` (regla 4 de acoplamiento) [LT 6], [guía B1 T15].

Endpoints de `core` (p. ej. `PATCH /configuracion`) deben dejar registro en la
bitácora, pero `core` no puede importar `auditoria` (está en un nivel superior). Por
eso `auditoria` registra aquí su `registrar` al arrancar (lo hace
`auditoria.manejadores`) y `core` solo llama a este gancho, en la MISMA transacción
del caso de uso (si se revierte, la fila tampoco queda, igual que `auditoria.registrar`).

Si nadie registró el gancho (p. ej. una prueba que no importa `auditoria`), no hace
nada: el registro es un efecto transversal, no la operación del usuario.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

_registrador: Callable[..., None] | None = None


def registrar_al_bitacora(funcion: Callable[..., None]) -> None:
    """`auditoria` registra aquí su `servicio.registrar` (regla 4)."""
    global _registrador
    _registrador = funcion


def registrar(
    db: Any,
    usuario: Any,
    accion: str,
    tabla: str | None = None,
    registro_id: int | None = None,
    antes: dict | None = None,
    despues: dict | None = None,
) -> None:
    """Escribe en la bitácora en la transacción del caso de uso, vía el gancho."""
    if _registrador is None:
        return
    _registrador(db, usuario, accion, tabla, registro_id, antes, despues)
