"""Rutas HTTP de `convenios` [API 10]. Solo traduce HTTP ↔ servicio [LT 5.2]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.convenios import servicio
from sgda.modulos.convenios.esquemas import (
    FiltrosCambiosConvenio,
    FiltrosConvenios,
    FiltrosFestivos,
)

router = APIRouter(tags=["convenios"])


@router.get("/convenios")
def listar_convenios(
    filtros: Annotated[FiltrosConvenios, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_convenios(db, usuario, filtros)


# IMPORTANTE: `/convenios/cambios` antes de `/convenios/{convenio_id}` para no
# interpretarlo como entero.
@router.get("/convenios/cambios")
def listar_cambios(
    filtros: Annotated[FiltrosCambiosConvenio, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_cambios(db, usuario, filtros)


@router.get("/convenios/{convenio_id}")
def obtener_convenio(
    convenio_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_convenio(db, usuario, convenio_id)


@router.get("/servicios-medicos")
def listar_servicios_medicos(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_servicios_medicos(db, usuario)


@router.get("/festivos")
def listar_festivos(
    filtros: Annotated[FiltrosFestivos, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_festivos(db, usuario, filtros)
