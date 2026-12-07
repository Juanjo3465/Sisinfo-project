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
    CostoNuevo,
    FiltroFranjas,
    FiltrosMenusDietas,
    FiltrosPeriodos,
    FranjaEditar,
    FranjaNueva,
    HorarioNuevo,
    ImpuestoNuevo,
    IncrementoAplicar,
    IncrementoPrevisualizar,
    MenuDietaEditar,
    MenuDietaNuevo,
    PeriodoNuevo,
    ReglaNueva,
)

router = APIRouter(tags=["parametros"])


# --- Catálogo: dietas, menús y costos [API 6] -----------------------------------


@router.get("/menus-dietas")
def listar_menus_dietas(
    filtros: Annotated[FiltrosMenusDietas, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_menus_dietas(db, usuario, filtros)


@router.post("/menus-dietas", status_code=201)
@con_idempotencia
def crear_menu_dieta(
    entrada: MenuDietaNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.crear_menu_dieta(db, usuario, entrada)

    return _hacer(db)


@router.get("/menus-dietas/{menu_dieta_id}")
def obtener_menu_dieta(
    menu_dieta_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_menu_dieta(db, usuario, menu_dieta_id)


@router.patch("/menus-dietas/{menu_dieta_id}")
def editar_menu_dieta(
    menu_dieta_id: int,
    entrada: MenuDietaEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.editar_menu_dieta(db, usuario, menu_dieta_id, entrada)

    return _hacer(db)


@router.get("/menus-dietas/{menu_dieta_id}/costos")
def historial_costos(
    menu_dieta_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.historial_costos(db, usuario, menu_dieta_id)


@router.post("/menus-dietas/{menu_dieta_id}/costos", status_code=201)
@con_idempotencia
def registrar_costo(
    menu_dieta_id: int,
    entrada: CostoNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.registrar_costo(db, usuario, menu_dieta_id, entrada)

    return _hacer(db)


# --- Incrementos de precio [API 6] ----------------------------------------------


@router.post("/incrementos-precio/previsualizar")
def previsualizar_incremento(
    entrada: IncrementoPrevisualizar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    # Consulta sin efectos: no exige Idempotency-Key ni @caso_de_uso [guía P2 §2.11].
    return servicio.previsualizar_incremento(db, usuario, entrada)


@router.post("/incrementos-precio", status_code=201)
@con_idempotencia
def aplicar_incremento(
    entrada: IncrementoAplicar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.aplicar_incremento(db, usuario, entrada)

    return _hacer(db)


# --- Impuestos [API 6] ----------------------------------------------------------


@router.get("/impuestos")
def listar_impuestos(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_impuestos(db, usuario)


@router.post("/impuestos", status_code=201)
@con_idempotencia
def registrar_impuesto(
    entrada: ImpuestoNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.registrar_impuesto(db, usuario, entrada)

    return _hacer(db)


# --- Franjas, horarios y reglas [API 6] -----------------------------------------


@router.get("/franjas")
def listar_franjas(
    filtro: Annotated[FiltroFranjas, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_franjas(
        db, usuario, filtro.fecha, incluir_inactivas=filtro.incluir_inactivas
    )


@router.post("/franjas", status_code=201)
@con_idempotencia
def crear_franja(
    entrada: FranjaNueva,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.crear_franja(db, usuario, entrada)

    return _hacer(db)


@router.patch("/franjas/{franja_id}")
def editar_franja(
    franja_id: int,
    entrada: FranjaEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.editar_franja(db, usuario, franja_id, entrada)

    return _hacer(db)


@router.post("/franjas/{franja_id}/horarios", status_code=201)
@con_idempotencia
def registrar_horario(
    franja_id: int,
    entrada: HorarioNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.registrar_horario(db, usuario, franja_id, entrada)

    return _hacer(db)


@router.get("/franjas/{franja_id}/reglas")
def historial_reglas(
    franja_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.historial_reglas(db, usuario, franja_id)


@router.post("/franjas/{franja_id}/reglas", status_code=201)
@con_idempotencia
def registrar_regla(
    franja_id: int,
    entrada: ReglaNueva,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.registrar_regla(db, usuario, franja_id, entrada)

    return _hacer(db)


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

    with servicio.serializar_creacion_contrato(db):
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
