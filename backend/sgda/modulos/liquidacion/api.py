"""Rutas HTTP de `liquidacion` [API 13]. Solo traduce HTTP ↔ servicio [LT 5.2]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.liquidacion import servicio
from sgda.modulos.liquidacion.esquemas import FiltrosLiquidacion, FiltrosServiciosPrestados

router = APIRouter(tags=["liquidacion"])


@router.get("/liquidacion")
def consultar_liquidacion(
    filtros: Annotated[FiltrosLiquidacion, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.consultar_liquidacion(db, usuario, filtros)


@router.get("/servicios-prestados")
def listar_servicios_prestados(
    filtros: Annotated[FiltrosServiciosPrestados, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_servicios_prestados(db, usuario, filtros)


@router.get("/periodos/{periodo_id}/liquidacion")
def obtener_liquidacion_periodo(
    periodo_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    # Guarda la foto provisional: es una escritura, por eso va en un caso de uso.
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.obtener_liquidacion_periodo(db, usuario, periodo_id)

    return _hacer(db)
