"""Tarea programada de P5 (TP-04): `revisar_limites_envio` [API 9], [API 17]."""

from __future__ import annotations

from datetime import datetime

from sgda.core import tareas
from sgda.core.db import FabricaSesion

from . import servicio


@tareas.programada("revisar_limites_envio")
def revisar_limites_envio(ahora: datetime) -> None:
    with FabricaSesion() as db, db.begin():
        servicio.revisar_limites_envio(db, ahora)
