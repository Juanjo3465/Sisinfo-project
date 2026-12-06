"""Rutas de `cargas` [API 5]: subir (`POST /cargas`) y consultar (`GET /cargas...`).

Solo traduce HTTP ↔ servicio. `POST` responde 202 con `{trabajo, recurso}` [API 1.7]; el
frontend consulta el trabajo hasta que termina."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Query, UploadFile
from sqlalchemy.orm import Session

from sgda.core import trabajos
from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.paginacion import Pagina
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.cargas import servicio
from sgda.modulos.cargas.esquemas import (
    CargaDetalle,
    CargaItem,
    FiltrosCargas,
    FiltrosObservaciones,
    ObservacionItem,
)

router = APIRouter(prefix="/cargas", tags=["cargas"])


@router.post("", status_code=202)
@con_idempotencia
def subir(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
    tipo: Annotated[str, Form()],
    archivo: Annotated[UploadFile, File()],
    subtipo: Annotated[str | None, Form()] = None,
    fecha_servicio: Annotated[str | None, Form()] = None,
    franja_id: Annotated[str | None, Form()] = None,
    mes: Annotated[str | None, Form()] = None,
    modo: Annotated[str | None, Form()] = None,
    motivo: Annotated[str | None, Form()] = None,
) -> dict:
    creada = servicio.crear_carga(
        db,
        usuario,
        tipo=tipo,
        nombre_archivo=archivo.filename,
        flujo=archivo.file,
        subtipo=subtipo,
        campos_crudos={
            "fecha_servicio": fecha_servicio,
            "franja_id": franja_id,
            "mes": mes,
            "modo": modo,
            "motivo": motivo,
        },
    )
    return trabajos.respuesta_aceptada(creada.trabajo, f"/api/v1/cargas/{creada.carga_id}")


@router.get("")
def listar(
    filtros: Annotated[FiltrosCargas, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> Pagina[CargaItem]:
    return servicio.listar_cargas(db, usuario, filtros)


@router.get("/{carga_id}")
def detalle(
    carga_id: Annotated[int, Path(ge=1)],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> CargaDetalle:
    return servicio.obtener_carga(db, usuario, carga_id)


@router.get("/{carga_id}/observaciones")
def observaciones(
    carga_id: Annotated[int, Path(ge=1)],
    filtros: Annotated[FiltrosObservaciones, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> Pagina[ObservacionItem]:
    return servicio.listar_observaciones(db, usuario, carga_id, filtros)
