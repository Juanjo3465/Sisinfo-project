"""Avisos de novedades abiertas por rol en Inicio (P9) [API 4], [LT 5.4].

Se registra en `inicio.registrar_avisos` al importarse (lo hace `sgda.main` y el
trabajador). Cada rol destino ve un aviso con cuántas novedades abiertas le llegan.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.cierre.modelos import Novedad, NovedadDestino
from sgda.modulos.inicio import servicio as inicio

# Roles que reciben novedades (todos los destinos posibles salvo admin_ti).
_ROLES_CON_NOVEDADES = ("hoteleria", "nutricion", "enfermeria", "contratista", "docencia")


def _avisos_novedades(rol_base: str):
    def proveedor(db: Session, _usuario: Any, _ahora: datetime) -> list[dict[str, Any]]:
        total = (
            db.scalar(
                select(func.count())
                .select_from(Novedad)
                .join(NovedadDestino, NovedadDestino.novedad_id == Novedad.id)
                .where(NovedadDestino.rol_codigo == rol_base, Novedad.estado == "abierta")
            )
            or 0
        )
        if total == 0:
            return []
        plural = "novedades" if total != 1 else "novedad"
        ruta = "/hoteleria/novedades" if rol_base == "hoteleria" else f"/{rol_base}/novedades"
        return [
            {
                "tipo": "novedad",
                "id": f"novedades-abiertas-{rol_base}",
                "texto": f"Tienes {total} {plural} por revisar.",
                "en": ahora_utc(),
                "ruta": ruta,
            }
        ]

    return proveedor


def registrar() -> None:
    """Registra el proveedor de avisos de cada rol (idempotente)."""
    for rol in _ROLES_CON_NOVEDADES:
        inicio.registrar_avisos(rol, _avisos_novedades(rol))


registrar()

__all__ = ["registrar"]
