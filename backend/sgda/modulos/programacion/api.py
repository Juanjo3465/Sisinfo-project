from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.esquemas import (
    CancelacionDieta,
    ConsultaBorrador,
    CriterioEditar,
    CriterioNuevo,
    EquivalenciaEditar,
    EquivalenciaNueva,
    FiltrosConsumos,
    FiltrosDietas,
    FiltrosEquivalencias,
    FiltrosPacientes,
    FiltrosProgramacion,
    FiltrosVersiones,
    OrdenCriterios,
    RespuestaCriterios,
    RespuestaServicios,
    RetiroVersion,
    SeccionEditar,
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


@router.get("/criterios-prioridad", response_model=RespuestaCriterios)
def listar_criterios(
    db: Annotated[Session, Depends(sesion_bd)],
    _usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
) -> RespuestaCriterios:
    return servicio.listar_criterios(db)


@router.post("/criterios-prioridad", status_code=201)
@con_idempotencia
def crear_criterio(
    entrada: CriterioNuevo,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.crear_criterio(db, usuario, entrada)

    return _hacer(db)


@router.post("/criterios-prioridad/orden")
@con_idempotencia
def ordenar_criterios(
    entrada: OrdenCriterios,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.ordenar_criterios(db, usuario, entrada)

    return _hacer(db)


@router.patch("/criterios-prioridad/{criterio_id}")
def editar_criterio(
    criterio_id: int,
    entrada: CriterioEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.editar_criterio(db, usuario, criterio_id, entrada)

    return _hacer(db)


@router.patch("/secciones/{seccion_id}")
def editar_seccion(
    seccion_id: int,
    entrada: SeccionEditar,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.editar_seccion(db, usuario, seccion_id, entrada)

    return _hacer(db)


@router.get("/programacion/hoy")
def programacion_hoy(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.programacion_hoy(db, usuario)

    return _hacer(db)


@router.get("/versiones-programacion/borrador")
def ver_borrador(
    consulta: Annotated[ConsultaBorrador, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.ver_borrador(db, usuario, consulta.fecha, consulta.franja_id)

    return _hacer(db)


@router.get("/versiones-programacion")
def listar_versiones(
    filtros: Annotated[FiltrosVersiones, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_versiones(db, usuario, filtros)


@router.get("/versiones-programacion/{version_id:int}")
def obtener_version(
    version_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_version(db, usuario, version_id)


@router.post("/versiones-programacion/{version_id}/publicar")
@con_idempotencia
def publicar_version(
    version_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.publicar_version(db, usuario, version_id)

    return _hacer(db)


@router.post("/versiones-programacion/{version_id}/retirar")
@con_idempotencia
def retirar_version(
    version_id: int,
    entrada: RetiroVersion,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.retirar_version(db, usuario, version_id, entrada.motivo)

    return _hacer(db)


@router.post("/versiones-programacion/{version_id}/vista")
@con_idempotencia
def marcar_vista(
    version_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.marcar_vista(db, usuario, version_id)

    return _hacer(db)


@router.get("/programacion")
def programacion_del_dia(
    filtros: Annotated[FiltrosProgramacion, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.programacion_del_dia(db, usuario, filtros)


@router.get("/dietas-programadas")
def listar_dietas(
    filtros: Annotated[FiltrosDietas, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_dietas(db, usuario, filtros)


@router.get("/dietas-programadas/{dieta_id:int}")
def obtener_dieta(
    dieta_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_dieta(db, usuario, dieta_id)


@router.post("/dietas-programadas/{dieta_id}/cancelar")
@con_idempotencia
def cancelar_dieta(
    dieta_id: int,
    entrada: CancelacionDieta,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.cancelar_dieta(db, usuario, dieta_id, entrada.motivo)

    return _hacer(db)


@router.get("/pacientes")
def buscar_pacientes(
    filtros: Annotated[FiltrosPacientes, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.buscar_pacientes(db, usuario, filtros)


@router.get("/pacientes/{paciente_id}")
def ficha_paciente(
    paciente_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.ficha_paciente(db, usuario, paciente_id)


@router.get("/pacientes/{paciente_id}/consumos")
def consumos_paciente(
    paciente_id: int,
    filtros: Annotated[FiltrosConsumos, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.consumos_paciente(db, usuario, paciente_id, filtros)
