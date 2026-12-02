"""`GET /salud` [API 2], [LT 8.4], [guía B1 T16].

Dos niveles:
- `GET /salud/vivo`: el proceso responde (simple). Lo usa el healthcheck de Docker,
  para que una caída de MinIO o MySQL no reinicie el backend en bucle.
- `GET /salud`: «listo» — base, almacenamiento, último latido del trabajador,
  trabajos pendientes/fallidos. 200 si todo está bien; 503 si la base o el
  almacenamiento no responden, el latido es viejo o los pendientes se acumulan.

Sin sesión (Nginx lo restringe a la red interna, T2). La respuesta solo trae códigos
y conteos, nunca texto de excepciones, versiones de MySQL ni nombres de contenedores;
el detalle de un fallo va al log con el id de la petición.

El chequeo del almacenamiento (MinIO/S3) lo aporta `archivos` (B2) por un gancho:
`core` no puede importar boto3 (contrato `boto3-solo-archivos`). Si nadie lo registró,
`/salud` reporta `almacenamiento: "no_configurado"` y no falla por eso.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Response
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.salud")

_chequeo_almacenamiento: Callable[[], bool] | None = None
_motor_cache: Engine | None = None


def registrar_chequeo_almacenamiento(funcion: Callable[[], bool]) -> None:
    """`archivos` (B2) registra aquí un `head_bucket` con boto3 (sin escribir)."""
    global _chequeo_almacenamiento
    _chequeo_almacenamiento = funcion


def _motor_salud() -> Engine:
    """Motor propio con tiempos de espera cortos: un MySQL colgado o el pool agotado
    hacen fallar el chequeo rápido, no cuelgan `/salud` ni agotan los workers."""
    global _motor_cache
    if _motor_cache is None:
        from sgda.core.config import ajustes

        _motor_cache = create_engine(
            ajustes.url_bd,
            pool_size=1,
            max_overflow=1,
            pool_timeout=2,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 2, "read_timeout": 3},
        )
    return _motor_cache


def estado(engine: Engine, ahora: datetime) -> tuple[bool, dict]:
    """Devuelve (listo, detalle). El detalle no lleva datos sensibles."""
    from sgda.core.config import ajustes

    momento = ahora.replace(tzinfo=None)
    det: dict = {
        "base": "error",
        "almacenamiento": "no_configurado",
        "latido_s": None,
        "trabajos_pendientes": 0,
        "mas_viejo_s": None,
        "trabajos_fallidos": 0,
    }
    try:
        with engine.connect() as con:
            con.execute(text("SELECT 1"))
            det["base"] = "ok"
            ultimo = con.execute(
                text("SELECT MAX(ultimo_latido_en) FROM latido_trabajador")
            ).scalar()
            det["latido_s"] = int((momento - ultimo).total_seconds()) if ultimo else None
            det["trabajos_pendientes"] = con.execute(
                text("SELECT COUNT(*) FROM trabajo WHERE estado = 'pendiente'")
            ).scalar_one()
            mas_viejo = con.execute(
                text("SELECT MIN(creado_en) FROM trabajo WHERE estado = 'pendiente'")
            ).scalar()
            det["mas_viejo_s"] = int((momento - mas_viejo).total_seconds()) if mas_viejo else None
            det["trabajos_fallidos"] = con.execute(
                text("SELECT COUNT(*) FROM trabajo WHERE estado = 'fallido'")
            ).scalar_one()
    except Exception:  # noqa: BLE001 - el detalle va al log, no al cliente
        _log.exception("no se pudo comprobar la base en /salud")
        return False, det

    if _chequeo_almacenamiento is not None:
        try:
            det["almacenamiento"] = "ok" if _chequeo_almacenamiento() else "error"
        except Exception:  # noqa: BLE001
            _log.exception("no se pudo comprobar el almacenamiento en /salud")
            det["almacenamiento"] = "error"

    # Latido: se usa el último de CUALQUIER trabajador. Sin filas (arranque en frío)
    # se considera NO listo (503): el trabajador aún no ha latido.
    latido_ok = det["latido_s"] is not None and det["latido_s"] <= ajustes.salud_latido_max_s
    pendientes_ok = det["trabajos_pendientes"] <= ajustes.salud_pendientes_max
    almacen_ok = det["almacenamiento"] != "error"
    listo = det["base"] == "ok" and almacen_ok and latido_ok and pendientes_ok
    return listo, det


router = APIRouter(tags=["salud"])


@router.get("/salud/vivo")
def vivo() -> dict:
    """Nivel simple: el proceso responde. Lo usa el healthcheck de Docker."""
    return {"estado": "vivo"}


@router.get("/salud")
def salud(respuesta: Response) -> dict:
    listo, detalle = estado(_motor_salud(), ahora_utc())
    respuesta.status_code = 200 if listo else 503
    return {"estado": "listo" if listo else "degradado", **detalle}


__all__ = ["estado", "registrar_chequeo_almacenamiento", "router", "salud", "vivo"]
