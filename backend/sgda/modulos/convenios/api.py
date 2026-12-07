"""Rutas HTTP de `convenios` [API 10]. Solo traduce HTTP ↔ servicio [LT 5.2]."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.convenios import servicio
from sgda.modulos.convenios.esquemas import (
    ConvenioCrear,
    ConvenioEditar,
    FestivoCrear,
    FiltrosCambiosConvenio,
    FiltrosConvenios,
    FiltrosFestivos,
    MotivoEntrada,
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


@router.post("/convenios", status_code=201)
@con_idempotencia
def crear_convenio(
    entrada: ConvenioCrear,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.crear_convenio(db, usuario, entrada)

    return _hacer(db)


@router.patch("/convenios/{convenio_id}")
def editar_convenio(
    convenio_id: int,
    entrada: ConvenioEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.editar_convenio(db, usuario, convenio_id, entrada)

    return _hacer(db)


@router.post("/convenios/{convenio_id}/terminar")
@con_idempotencia
def terminar_convenio(
    convenio_id: int,
    entrada: MotivoEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.terminar_convenio(db, usuario, convenio_id, entrada)

    return _hacer(db)


@router.post("/festivos", status_code=201)
@con_idempotencia
def guardar_festivo(
    entrada: FestivoCrear,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.guardar_festivo(db, usuario, entrada)

    return _hacer(db)


@router.post("/festivos/{fecha}/deshabilitar")
@con_idempotencia
def deshabilitar_festivo(
    fecha: date,
    entrada: MotivoEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.deshabilitar_festivo(db, usuario, fecha, entrada)

    return _hacer(db)
