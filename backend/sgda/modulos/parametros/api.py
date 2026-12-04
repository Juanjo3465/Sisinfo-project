"""Rutas de `parametros` [API 6]: contrato, catálogo, costos, incrementos,
impuestos, franjas y periodos. `api.py` solo traduce HTTP ↔ servicio [LT 5.2]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.parametros import servicio
from sgda.modulos.parametros.esquemas import (
    ContratoEditar,
    ContratoNuevo,
    FiltrosPeriodos,
    PeriodoNuevo,
)

router = APIRouter(tags=["parametros"])


# --- Contrato [API 6] -----------------------------------------------------------


@router.get("/contrato")
def obtener_contrato(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_contrato(db, usuario)


@router.get("/contratos")
def listar_contratos(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_contratos(db, usuario)


@router.post("/contratos", status_code=201)
@con_idempotencia
def crear_contrato(
    entrada: ContratoNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.crear_contrato(db, usuario, entrada)

    return _hacer(db)


@router.patch("/contrato")
def editar_contrato(
    entrada: ContratoEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.editar_contrato(db, usuario, entrada)

    return _hacer(db)


# --- Periodos [API 6] -----------------------------------------------------------


@router.get("/periodos")
def listar_periodos(
    filtros: Annotated[FiltrosPeriodos, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_periodos(db, usuario, filtros)


@router.post("/periodos", status_code=201)
@con_idempotencia
def abrir_periodo(
    entrada: PeriodoNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.abrir_periodo(db, usuario, entrada)

    return _hacer(db)
