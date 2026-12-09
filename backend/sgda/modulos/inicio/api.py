"""Rutas HTTP del módulo `inicio`: `/panel` y `/notificaciones` [API 4]."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.inicio.esquemas import RespuestaNotificaciones, RespuestaPanel
from sgda.modulos.inicio.servicio import (
    LIMITE_AVISOS,
    LIMITE_AVISOS_MAX,
    construir_panel,
    obtener_notificaciones,
)

router = APIRouter(tags=["inicio"])


@router.get("/panel", response_model=RespuestaPanel)
def ver_panel(
    db: Annotated[Session, Depends(sesion_bd)],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
) -> RespuestaPanel:
    """Devuelve los bloques de resumen registrados para el rol del usuario."""
    return construir_panel(db, usuario)


@router.get("/notificaciones", response_model=RespuestaNotificaciones)
def listar_notificaciones(
    db: Annotated[Session, Depends(sesion_bd)],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    desde: datetime | None = None,
    antes: datetime | None = None,
    limite: int = LIMITE_AVISOS,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
) -> Response:
    """Devuelve los avisos recientes con soporte de ETag / 304 Not Modified. Cursor temporal
    (F-1): `antes` pagina hacia atrás y `limite` acota la página (ver `siguiente`)."""
    limite = max(1, min(limite, LIMITE_AVISOS_MAX))
    respuesta, etag = obtener_notificaciones(db, usuario, desde=desde, antes=antes, limite=limite)
    encabezados = {"ETag": etag, "Cache-Control": "no-cache"}

    if if_none_match:
        etags_cliente = {parte.strip() for parte in if_none_match.split(",")}
        if etag in etags_cliente or "*" in etags_cliente:
            return Response(status_code=304, headers=encabezados)

    return JSONResponse(
        content=respuesta.model_dump(mode="json"),
        headers=encabezados,
    )
