"""Rutas HTTP de `cierre` (P9) [API 12]. Traduce HTTP <-> servicio, sin lógica."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.trabajos import respuesta_aceptada
from sgda.modulos.cierre import servicio
from sgda.modulos.cierre.esquemas import CerrarPeriodoEntrada

router = APIRouter(tags=["cierre"])


@router.get("/periodos/{periodo_id}")
def obtener_periodo(
    periodo_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_periodo(db, usuario, periodo_id)


@router.post("/periodos/{periodo_id}/cerrar", status_code=202)
@con_idempotencia
def cerrar_periodo(
    periodo_id: int,
    datos: CerrarPeriodoEntrada,
    respuesta: Response,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    resultado = servicio.cerrar_periodo(db, usuario, periodo_id, datos.justificacion)
    return respuesta_aceptada(resultado["trabajo"], recurso=f"/periodos/{periodo_id}")


__all__ = ["router"]
