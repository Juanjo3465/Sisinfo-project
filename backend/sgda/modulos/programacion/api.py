from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.esquemas import (
    EquivalenciaEditar,
    EquivalenciaNueva,
    FiltrosEquivalencias,
    RespuestaServicios,
)

router = APIRouter(tags=["programacion"])


@router.get("/servicios", response_model=RespuestaServicios)
def listar_servicios(
    db: Annotated[Session, Depends(sesion_bd)],
    _usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
) -> RespuestaServicios:
    return servicio.listar_servicios(db)


@router.get("/equivalencias")
def listar_equivalencias(
    filtros: Annotated[FiltrosEquivalencias, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_equivalencias(db, usuario, filtros)


@router.post("/equivalencias", status_code=201)
@con_idempotencia
def crear_equivalencia(
    entrada: EquivalenciaNueva,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.crear_equivalencia(db, usuario, entrada)

    return _hacer(db)


@router.patch("/equivalencias/{equivalencia_id}")
def editar_equivalencia(
    equivalencia_id: int,
    entrada: EquivalenciaEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.editar_equivalencia(db, usuario, equivalencia_id, entrada)

    return _hacer(db)
