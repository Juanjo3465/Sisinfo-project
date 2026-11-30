"""Servicio de la bitácora [MD 14], [API 1.11], [LT 6].

- `registrar(...)`: escribe en la bitácora DENTRO de la transacción del caso de uso
  (si la operación se revierte, la fila tampoco queda).
- `registrar_evento_seguridad(...)`: eventos que ocurren cuando el caso de uso se
  revierte (403, ingreso fallido). Se escriben en una sesión APARTE y corta, para
  que sobrevivan al rollback.
- `diferencias(...)`: deja en `antes`/`despues` solo los campos que cambiaron.

No hay endpoint de consulta en el MVP [API 1.11].
"""

from __future__ import annotations

from typing import Any

from sgda.core.db import FabricaSesion
from sgda.core.registro import id_peticion_var
from sgda.core.tiempo import ahora_utc
from sgda.modulos.auditoria.modelos import Bitacora


class Acciones:
    """Acciones de la bitácora [MD 14]. Cada paquete agrega las suyas."""

    CREAR = "crear"
    MODIFICAR = "modificar"
    ANULAR = "anular"
    PUBLICAR = "publicar"
    APROBAR = "aprobar"
    EXPORTAR = "exportar"
    DESCARGAR = "descargar"
    INGRESO_FALLIDO = "ingreso_fallido"
    PERMISO_NEGADO = "permiso_negado"


def diferencias(antes: dict, despues: dict) -> tuple[dict, dict]:
    """Devuelve (antes, despues) solo con los campos que cambiaron [API 1.11]."""
    claves = [k for k in despues if antes.get(k) != despues.get(k)]
    return ({k: antes.get(k) for k in claves}, {k: despues.get(k) for k in claves})


def _fila(
    usuario: Any,
    accion: str,
    tabla: str | None,
    registro_id: int | None,
    antes: dict | None,
    despues: dict | None,
) -> Bitacora:
    return Bitacora(
        en=ahora_utc().replace(tzinfo=None),  # UTC, sin zona (DATETIME de MySQL)
        usuario_id=getattr(usuario, "id", None),
        rol=getattr(usuario, "rol", None),
        ip=getattr(usuario, "ip", None),
        accion=accion,
        tabla=tabla,
        registro_id=registro_id,
        antes=antes,
        despues=despues,
        id_peticion=id_peticion_var.get(),
    )


def registrar(
    db,
    usuario: Any,
    accion: str,
    tabla: str | None = None,
    registro_id: int | None = None,
    antes: dict | None = None,
    despues: dict | None = None,
) -> None:
    """Escribe en la bitácora en la MISMA transacción del caso de uso."""
    db.add(_fila(usuario, accion, tabla, registro_id, antes, despues))


def registrar_evento_seguridad(
    usuario: Any,
    accion: str,
    tabla: str | None = None,
    registro_id: int | None = None,
) -> None:
    """Escribe un evento de seguridad en una sesión APARTE (sobrevive al rollback
    del caso de uso que lo originó: 403, ingreso fallido)."""
    with FabricaSesion() as db, db.begin():
        db.add(_fila(usuario, accion, tabla, registro_id, None, None))
