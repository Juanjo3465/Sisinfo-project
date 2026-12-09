"""Bloque de Inicio del contratista: envíos de hoy [LT 5.4], [guía P5 T3b].

Se registra al importar el submódulo; el registro es idempotente."""

from __future__ import annotations

from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.inicio import servicio as inicio

from . import servicio


def resumen_contratista(db: Session, _usuario) -> list[dict]:
    hoy = fecha_local(ahora_utc())
    r = servicio.resumen_envios_periodo(db, hoy, hoy)
    return [
        {
            "id": "envios_hoy",
            "titulo": "Envíos de hoy",
            "valor": str(r["envios"]),
            "detalle": f"{r['tardios']} tardíos · {r['contingencia']} por contingencia",
            "tono": "atencion" if r["tardios"] else "neutro",
            "accion": {"texto": "Ver historial", "ruta": "/contratista/historial"},
        }
    ]


inicio.registrar_resumen("contratista", resumen_contratista)
