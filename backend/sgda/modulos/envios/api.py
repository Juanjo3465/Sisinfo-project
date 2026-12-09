"""Rutas HTTP de envíos bajo `/api/v1/envios` [API 9]. Sin lógica de negocio."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual

from . import servicio
from .esquemas import EnvioNuevo, FiltrosEnvios, MarcaEntregaNueva

router = APIRouter(tags=["envios"])

Usuario = Annotated[UsuarioActual, Depends(usuario_actual)]
Db = Annotated[Session, Depends(sesion_bd)]


@router.post("/envios", status_code=201)
@con_idempotencia
def confirmar(datos: EnvioNuevo, usuario: Usuario, db: Db) -> dict:
    return servicio.confirmar(db, usuario, datos)


@router.post("/marcas-entrega")
@con_idempotencia
def marcar_entrega(datos: MarcaEntregaNueva, usuario: Usuario, db: Db) -> dict:
    return servicio.marcar_entrega(db, usuario, datos)


@router.get("/envios")
def listar(filtros: Annotated[FiltrosEnvios, Query()], usuario: Usuario, db: Db) -> dict:
    return servicio.listar(db, usuario, filtros)


@router.get("/envios/{envio_id:int}")
def detalle(envio_id: int, usuario: Usuario, db: Db) -> dict:
    return servicio.detalle(db, usuario, envio_id)
