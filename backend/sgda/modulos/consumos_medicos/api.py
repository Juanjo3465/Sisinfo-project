"""Rutas HTTP de `consumos_medicos` [API 11]. Solo traduce HTTP ↔ servicio [LT 5.2]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.consumos_medicos import servicio
from sgda.modulos.consumos_medicos.esquemas import (
    ComidaMedicoCrear,
    ComidaMedicoEditar,
    FiltrosComidas,
    FiltrosComidasMedico,
    FiltrosMarcaciones,
    FiltrosMedicos,
)

router = APIRouter(tags=["consumos_medicos"])


@router.get("/medicos")
def buscar_medicos(
    filtros: Annotated[FiltrosMedicos, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.buscar_medicos(db, usuario, filtros)


@router.get("/medicos/{medico_id}/comidas")
def listar_comidas_de_medico(
    medico_id: int,
    filtros: Annotated[FiltrosComidasMedico, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_comidas_de_medico(db, usuario, medico_id, filtros)


@router.get("/comidas-medicos")
def listar_comidas(
    filtros: Annotated[FiltrosComidas, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_comidas(db, usuario, filtros)


@router.post("/comidas-medicos", status_code=201)
@con_idempotencia
def registrar_comida(
    entrada: ComidaMedicoCrear,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.registrar_comida(db, usuario, entrada)

    return _hacer(db)


@router.get("/comidas-medicos/{comida_id}")
def obtener_comida(
    comida_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_comida(db, usuario, comida_id)


@router.patch("/comidas-medicos/{comida_id}")
def editar_comida(
    comida_id: int,
    entrada: ComidaMedicoEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.editar_comida(db, usuario, comida_id, entrada)

    return _hacer(db)


@router.get("/marcaciones")
def listar_marcaciones(
    filtros: Annotated[FiltrosMarcaciones, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_marcaciones(db, usuario, filtros)
