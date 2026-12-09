"""Rutas HTTP de peticiones extra bajo `/api/v1/peticiones-extra` [API 8]. Sin lógica de
negocio: traduce HTTP ↔ servicio."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual

from . import servicio
from .esquemas import FiltrosPeticiones, PeticionEditar, PeticionNueva

router = APIRouter(prefix="/peticiones-extra", tags=["peticiones"])

Usuario = Annotated[UsuarioActual, Depends(usuario_actual)]
Db = Annotated[Session, Depends(sesion_bd)]


@router.post("", status_code=201)
@con_idempotencia
def registrar(datos: PeticionNueva, usuario: Usuario, db: Db) -> dict:
    return servicio.registrar(db, usuario, datos)


@router.get("")
def listar(filtros: Annotated[FiltrosPeticiones, Query()], usuario: Usuario, db: Db) -> dict:
    return servicio.listar(db, usuario, filtros)


@router.get("/{peticion_id:int}")
def detalle(peticion_id: int, usuario: Usuario, db: Db) -> dict:
    return servicio.detalle(db, usuario, peticion_id)


@router.patch("/{peticion_id:int}")
def modificar(peticion_id: int, datos: PeticionEditar, usuario: Usuario, db: Db) -> dict:
    return servicio.modificar(db, usuario, peticion_id, datos)


@router.post("/{peticion_id:int}/cancelar")
@con_idempotencia
def cancelar(peticion_id: int, usuario: Usuario, db: Db) -> dict:
    return servicio.cancelar(db, usuario, peticion_id)


@router.post("/{peticion_id:int}/vista")
@con_idempotencia
def marcar_vista(peticion_id: int, usuario: Usuario, db: Db) -> dict:
    return servicio.marcar_vista(db, usuario, peticion_id)
