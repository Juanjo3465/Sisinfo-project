"""Depuración de exportaciones vencidas [TP-04], [MD 5 `archivo.expira_en`], [LT 9.1].

Las exportaciones duran 7 días. Pasado ese plazo se borra el **objeto** de S3; la fila de
`archivo` se conserva (RNF-07: no se borra en tablas del negocio) y `GET /archivos/{id}`
responde 404 por su `expira_en`.

El trabajador la llama al final de `depurar_tecnicas` (a diario) mediante el gancho
`tareas.registrar_gancho_exportaciones`. Es idempotente y solo mira las exportaciones que
vencieron en los últimos `VENTANA_REPROCESO` días: así una caída de unos días se recupera
sin revisar toda la tabla (que no tiene índice por `expira_en`).

Los objetos se nombran por su hash, así que dos archivos con el mismo contenido comparten
objeto: no se borra si alguna carga o exportación vigente lo usa.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sgda.core.db import FabricaSesion
from sgda.modulos.archivos import almacenamiento, repositorio

_log = logging.getLogger("sgda.archivos")

VENTANA_REPROCESO = timedelta(days=30)
LOTE = 500


def depurar_exportaciones(ahora: datetime) -> None:
    """Borra de S3 los objetos de exportaciones vencidas. Si S3 falla con un objeto
    sigue con los demás y al final lanza `AlmacenamientoNoDisponible` (la tarea lo
    registra y el siguiente ciclo lo reintenta)."""
    momento = ahora.astimezone(UTC).replace(tzinfo=None) if ahora.tzinfo else ahora
    desde = momento - VENTANA_REPROCESO
    borrados = 0
    compartidos = 0
    fallos = 0
    ultimo_error: Exception | None = None

    with FabricaSesion() as db:
        hashes = repositorio.hashes_vencidos(db, ahora=momento, desde=desde, limite=LOTE)
        for sha256 in hashes:
            if repositorio.hay_otra_referencia_vigente(db, sha256, momento):
                compartidos += 1
                continue
            try:
                almacenamiento.almacen().eliminar_objeto(sha256.hex())
                borrados += 1
            except almacenamiento.AlmacenamientoNoDisponible as error:
                fallos += 1
                ultimo_error = error

    _log.info(
        "depuración de exportaciones",
        extra={"borrados": borrados, "compartidos": compartidos, "fallos": fallos},
    )
    if ultimo_error is not None:
        raise ultimo_error
