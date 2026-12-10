"""Rutas HTTP de `cierre` (P9) [API 12]. Traduce HTTP <-> servicio, sin lógica."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.trabajos import respuesta_aceptada
from sgda.modulos.cierre import registros, servicio
from sgda.modulos.cierre.esquemas import (
    AjusteEntrada,
    AjustePrevisualizarEntrada,
    CerrarNovedadEntrada,
    CerrarPeriodoEntrada,
    FiltrosAjustes,
    FiltrosNovedades,
    ResolverNovedadEntrada,
    SeguimientoEntrada,
)

router = APIRouter(tags=["cierre"])
# Rutas de P8 (Datos del periodo y Trazabilidad, `cierre/registros.py`). Se copian las
# rutas en vez de `include_router` para que entren en las revisiones de `test_main.py`.
router.routes.extend(registros.router.routes)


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


@router.get("/novedades")
def listar_novedades(
    filtros: Annotated[FiltrosNovedades, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_novedades(db, usuario, filtros)


@router.get("/novedades/{novedad_id:int}")
def obtener_novedad(
    novedad_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_novedad(db, usuario, novedad_id)


@router.post("/novedades/{novedad_id}/seguimientos", status_code=201)
@con_idempotencia
def agregar_seguimiento(
    novedad_id: int,
    datos: SeguimientoEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.agregar_seguimiento(db, usuario, novedad_id, datos.descripcion)


@router.post("/novedades/{novedad_id}/cerrar")
@con_idempotencia
def cerrar_novedad(
    novedad_id: int,
    datos: CerrarNovedadEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.cerrar_novedad(db, usuario, novedad_id, datos.observacion)


@router.post("/novedades/{novedad_id}/resolver")
@con_idempotencia
def resolver_novedad(
    novedad_id: int,
    datos: ResolverNovedadEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.resolver_novedad(db, usuario, novedad_id, datos)


@router.post("/ajustes/previsualizar")
def previsualizar_ajuste(
    datos: AjustePrevisualizarEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.previsualizar_ajuste(db, usuario, datos)


@router.post("/ajustes", status_code=201)
@con_idempotencia
def registrar_ajuste(
    datos: AjusteEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.registrar_ajuste(db, usuario, datos)


@router.get("/periodos/{periodo_id}/ajustes")
def listar_ajustes(
    periodo_id: int,
    filtros: Annotated[FiltrosAjustes, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_ajustes(db, usuario, periodo_id, filtros)


@router.get("/ajustes/{ajuste_id}")
def obtener_ajuste(
    ajuste_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_ajuste(db, usuario, ajuste_id)


@router.post("/periodos/{periodo_id}/aprobar")
@con_idempotencia
def aprobar_periodo(
    periodo_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.aprobar_periodo(db, usuario, periodo_id)


__all__ = ["router"]
