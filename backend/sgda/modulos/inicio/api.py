"""Rutas HTTP del módulo `inicio`: `/panel` y `/notificaciones` [API 4]."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, cuerpo_error
from sgda.modulos.inicio.esquemas import RespuestaNotificaciones, RespuestaPanel
from sgda.modulos.inicio.servicio import construir_panel, obtener_notificaciones

enrutador = APIRouter(tags=["inicio"])


def usuario_autenticado() -> Any:
    """Resuelve el usuario autenticado delegando en `core.seguridad` si está disponible."""
    try:
        from sgda.core.seguridad import usuario_actual  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - mientras B1 integra core.seguridad
        raise RuntimeError("core.seguridad no está disponible todavía") from exc
    return usuario_actual


@enrutador.get("/panel", response_model=RespuestaPanel)
def ver_panel(
    db: Session = Depends(sesion_bd),  # noqa: B008
    usuario: Any = Depends(usuario_autenticado),  # noqa: B008
) -> RespuestaPanel:
    """Devuelve los bloques de resumen registrados para el rol del usuario."""
    return construir_panel(db, usuario)


@enrutador.get("/notificaciones", response_model=RespuestaNotificaciones)
def listar_notificaciones(
    desde: datetime | None = None,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(sesion_bd),  # noqa: B008
    usuario: Any = Depends(usuario_autenticado),  # noqa: B008
) -> Response:
    """Devuelve los avisos recientes con soporte de ETag / 304 Not Modified."""
    respuesta, etag = obtener_notificaciones(db, usuario, desde=desde)
    encabezados = {"ETag": etag, "Cache-Control": "no-cache"}

    if if_none_match:
        etags_cliente = {parte.strip() for parte in if_none_match.split(",")}
        if etag in etags_cliente or "*" in etags_cliente:
            return Response(status_code=304, headers=encabezados)

    return JSONResponse(
        content=respuesta.model_dump(mode="json"),
        headers=encabezados,
    )


def manejar_sin_permiso_local() -> JSONResponse:
    """Manejador auxiliar por si la app de prueba no monta los de `core.errores`."""
    return JSONResponse(
        status_code=403,
        content=cuerpo_error(Codigos.SIN_PERMISO, "No tienes permiso para ver notificaciones."),
    )
