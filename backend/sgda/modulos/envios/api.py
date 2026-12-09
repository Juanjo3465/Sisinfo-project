"""Rutas HTTP de envíos bajo `/api/v1/envios` [API 9]. Sin lógica de negocio."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual

from . import servicio
from .esquemas import EnvioNuevo

router = APIRouter(prefix="/envios", tags=["envios"])

Usuario = Annotated[UsuarioActual, Depends(usuario_actual)]
Db = Annotated[Session, Depends(sesion_bd)]


@router.post("", status_code=201)
@con_idempotencia
def confirmar(datos: EnvioNuevo, usuario: Usuario, db: Db) -> dict:
    return servicio.confirmar(db, usuario, datos)
