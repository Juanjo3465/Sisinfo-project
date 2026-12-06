"""Acceso a datos de `carga`, `carga_archivo`, `carga_alcance`, `fila_carga` y
`observacion_carga` [MD 5]. Único lugar que lee y escribe esas tablas.

Nada aquí confirma ni revierte: la transacción es del caso de uso o del lote del trabajo
que llama [LT 7.2]. Nunca se borra (RNF-07)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sgda.modulos.cargas.dominio import TIPOS_QUE_NO_BLOQUEAN
from sgda.modulos.cargas.modelos import (
    Carga,
    CargaAlcance,
    CargaArchivo,
    FilaCarga,
    ObservacionCarga,
)


def crear_carga(
    db: Session,
    *,
    tipo: str,
    subtipo: str | None,
    cargada_por: int,
    cargada_en: datetime,
    periodo_id: int | None,
    fecha_servicio: date | None,
    franja_id: int | None,
    tardia: bool,
    motivo: str | None,
) -> Carga:
    """Inserta la carga en `validando` con los contadores en cero y hace `flush`."""
    carga = Carga(
        tipo=tipo,
        subtipo=subtipo,
        cargada_por=cargada_por,
        cargada_en=cargada_en,
        periodo_id=periodo_id,
        fecha_servicio=fecha_servicio,
        franja_id=franja_id,
        tardia=tardia,
        motivo=motivo,
        filas_leidas=0,
        filas_validas=0,
        filas_con_error=0,
        filas_novedad=0,
        estado="validando",
    )
    db.add(carga)
    db.flush()
    return carga


def vincular_archivo(db: Session, carga_id: int, archivo_id: int) -> None:
    db.add(CargaArchivo(carga_id=carga_id, archivo_id=archivo_id))
    db.flush()


def obtener(db: Session, carga_id: int) -> Carga | None:
    return db.get(Carga, carga_id)


def obtener_bloqueada(db: Session, carga_id: int) -> Carga | None:
    """La carga con `FOR UPDATE`: para cambiar su estado dentro del bloqueo [LT 7.4]."""
    return db.execute(
        select(Carga).where(Carga.id == carga_id).with_for_update()
    ).scalar_one_or_none()


def archivo_id_de(db: Session, carga_id: int) -> int | None:
    return db.scalar(select(CargaArchivo.archivo_id).where(CargaArchivo.carga_id == carga_id))


def guardar_fila(
    db: Session,
    *,
    carga_id: int,
    numero_fila: int,
    datos_originales: dict[str, Any],
    seccion_id: int | None,
    paciente_id: int | None,
    cama_id: int | None,
    medico_id: int | None,
    fecha: date | None,
    franja_id: int | None,
    menu_dieta_id: int | None,
    cantidad: int | None,
    resultado: str | None,
    estado: str,
) -> FilaCarga:
    fila = FilaCarga(
        carga_id=carga_id,
        numero_fila=numero_fila,
        datos_originales=datos_originales,
        seccion_id=seccion_id,
        paciente_id=paciente_id,
        cama_id=cama_id,
        medico_id=medico_id,
        fecha=fecha,
        franja_id=franja_id,
        menu_dieta_id=menu_dieta_id,
        cantidad=cantidad,
        resultado=resultado,
        estado=estado,
    )
    db.add(fila)
    return fila


def guardar_observacion(
    db: Session,
    *,
    fila_carga_id: int,
    tipo: str,
    campo: str,
    valor_archivo: str | None,
    que_corregir: str,
    sugerencia: str | None,
    guardar_equivalencia: bool,
) -> ObservacionCarga:
    observacion = ObservacionCarga(
        fila_carga_id=fila_carga_id,
        tipo=tipo,
        campo=campo,
        valor_archivo=valor_archivo,
        que_corregir=que_corregir,
        sugerencia=sugerencia,
        guardar_equivalencia=guardar_equivalencia,
        estado="por_corregir",
    )
    db.add(observacion)
    return observacion


def filas_por_estado(db: Session, carga_id: int) -> dict[str, int]:
    """Conteo de filas de la carga por su estado (`valida`, `con_error`, `novedad`...)."""
    filas = db.execute(
        select(FilaCarga.estado, func.count())
        .where(FilaCarga.carga_id == carga_id)
        .group_by(FilaCarga.estado)
    ).all()
    return dict(filas)


def contar_observaciones_abiertas(db: Session, carga_id: int) -> int:
    """Observaciones sin resolver que **bloquean** (un aviso informativo no cuenta)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(
                FilaCarga.carga_id == carga_id,
                ObservacionCarga.estado == "por_corregir",
                ObservacionCarga.tipo.not_in(TIPOS_QUE_NO_BLOQUEAN),
            )
        )
        or 0
    )


def secciones_de_las_filas(db: Session, carga_id: int) -> list[int]:
    return list(
        db.scalars(
            select(FilaCarga.seccion_id)
            .where(FilaCarga.carga_id == carga_id, FilaCarga.seccion_id.is_not(None))
            .distinct()
        )
    )


def agregar_alcance(db: Session, carga_id: int, secciones: Iterable[int]) -> None:
    """Registra las secciones que trae la carga (sin repetir las ya guardadas)."""
    existentes = set(
        db.scalars(select(CargaAlcance.seccion_id).where(CargaAlcance.carga_id == carga_id))
    )
    for seccion_id in secciones:
        if seccion_id not in existentes:
            db.add(CargaAlcance(carga_id=carga_id, seccion_id=seccion_id))
    db.flush()


__all__ = [
    "agregar_alcance",
    "archivo_id_de",
    "contar_observaciones_abiertas",
    "crear_carga",
    "filas_por_estado",
    "guardar_fila",
    "guardar_observacion",
    "obtener",
    "obtener_bloqueada",
    "secciones_de_las_filas",
    "vincular_archivo",
]
