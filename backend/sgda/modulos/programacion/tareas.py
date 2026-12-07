from __future__ import annotations

from datetime import datetime

from sgda.core import tareas
from sgda.core.db import FabricaSesion
from sgda.modulos.programacion import servicio


@tareas.programada("marcar_versiones_definitivas")
def marcar_versiones_definitivas(ahora: datetime) -> None:
    with FabricaSesion() as db, db.begin():
        servicio.marcar_versiones_definitivas(db, ahora)
