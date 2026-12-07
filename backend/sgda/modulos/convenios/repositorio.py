"""Consultas SQLAlchemy de `convenios` [MD 10], [LT 9.4]."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
    ServicioMedico,
)


def consulta_convenios(
    mes: date,
    *,
    estado: str | None = None,
    servicio_medico_id: int | None = None,
    tipo_menu: str | None = None,
    q: str | None = None,
) -> Select[tuple[Convenio]]:
    """Consulta paginable de convenios de un mes; aprovecha el índice `mes_estado`."""
    consulta = (
        select(Convenio).join(Medico, Medico.id == Convenio.medico_id).where(Convenio.mes == mes)
    )
    if estado is not None:
        consulta = consulta.where(Convenio.estado == estado)
    if servicio_medico_id is not None:
        consulta = consulta.where(Convenio.servicio_medico_id == servicio_medico_id)
    if tipo_menu is not None:
        consulta = consulta.where(Convenio.tipo_menu == tipo_menu)
    if q:
        patron = f"%{q.strip()}%"
        consulta = consulta.where(
            or_(
                Medico.nombre_completo.ilike(patron),
                Medico.documento.ilike(patron),
            )
        )
    return consulta.order_by(Medico.nombre_completo.asc(), Convenio.id.asc())


def obtener_convenio(db: Session, convenio_id: int) -> Convenio | None:
    return db.get(Convenio, convenio_id)


def medicos_por_id(db: Session, medico_ids: Sequence[int]) -> dict[int, Medico]:
    if not medico_ids:
        return {}
    filas = db.scalars(select(Medico).where(Medico.id.in_(set(medico_ids)))).all()
    return {m.id: m for m in filas}


def servicios_por_id(db: Session, servicio_ids: Sequence[int]) -> dict[int, ServicioMedico]:
    if not servicio_ids:
        return {}
    filas = db.scalars(select(ServicioMedico).where(ServicioMedico.id.in_(set(servicio_ids)))).all()
    return {s.id: s for s in filas}


def cupos_por_convenios(db: Session, convenio_ids: Sequence[int]) -> dict[int, list[CupoComida]]:
    if not convenio_ids:
        return {}
    filas = db.scalars(
        select(CupoComida)
        .where(CupoComida.convenio_id.in_(set(convenio_ids)))
        .order_by(CupoComida.convenio_id.asc(), CupoComida.franja_id.asc())
    ).all()
    agrupados: dict[int, list[CupoComida]] = defaultdict(list)
    for fila in filas:
        agrupados[fila.convenio_id].append(fila)
    return agrupados


def fechas_especiales_por_convenios(
    db: Session, convenio_ids: Sequence[int]
) -> dict[int, list[FechaEspecial]]:
    if not convenio_ids:
        return {}
    filas = db.scalars(
        select(FechaEspecial)
        .where(FechaEspecial.convenio_id.in_(set(convenio_ids)))
        .order_by(
            FechaEspecial.convenio_id.asc(),
            FechaEspecial.fecha.asc(),
            FechaEspecial.franja_id.asc(),
        )
    ).all()
    agrupados: dict[int, list[FechaEspecial]] = defaultdict(list)
    for fila in filas:
        agrupados[fila.convenio_id].append(fila)
    return agrupados


def fechas_especiales_en_fecha(db: Session, fecha: date) -> list[FechaEspecial]:
    """Consulta por índice `fecha` sobre `fecha_especial` [MD 10]."""
    return list(
        db.scalars(
            select(FechaEspecial)
            .where(FechaEspecial.fecha == fecha)
            .order_by(FechaEspecial.convenio_id.asc(), FechaEspecial.franja_id.asc())
        ).all()
    )


def cambios_de_convenio(db: Session, convenio_id: int) -> list[CambioConvenio]:
    """Historial de un convenio; aprovecha el índice `convenio_en` (`convenio_id`, `en`)."""
    return list(
        db.scalars(
            select(CambioConvenio)
            .where(CambioConvenio.convenio_id == convenio_id)
            .order_by(CambioConvenio.en.desc(), CambioConvenio.id.desc())
        ).all()
    )


def consulta_cambios_convenios(
    *,
    desde_utc: datetime,
    hasta_utc_exclusivo: datetime,
    mes: date | None = None,
    cambio: str | None = None,
    origen: str | None = None,
    q: str | None = None,
) -> Select[tuple[CambioConvenio]]:
    """Consulta paginable del historial de convenios [API 10]."""
    consulta = (
        select(CambioConvenio)
        .join(Convenio, Convenio.id == CambioConvenio.convenio_id)
        .join(Medico, Medico.id == Convenio.medico_id)
        .where(
            CambioConvenio.en >= desde_utc,
            CambioConvenio.en < hasta_utc_exclusivo,
        )
    )
    if mes is not None:
        consulta = consulta.where(Convenio.mes == mes)
    if cambio is not None:
        consulta = consulta.where(CambioConvenio.cambio == cambio)
    if origen is not None:
        consulta = consulta.where(CambioConvenio.origen == origen)
    if q:
        patron = f"%{q.strip()}%"
        consulta = consulta.where(
            or_(
                Medico.nombre_completo.ilike(patron),
                Medico.documento.ilike(patron),
            )
        )
    return consulta.order_by(CambioConvenio.en.desc(), CambioConvenio.id.desc())


def convenios_por_id(db: Session, convenio_ids: Sequence[int]) -> dict[int, Convenio]:
    if not convenio_ids:
        return {}
    filas = db.scalars(select(Convenio).where(Convenio.id.in_(set(convenio_ids)))).all()
    return {c.id: c for c in filas}


def listar_servicios_medicos(db: Session) -> list[ServicioMedico]:
    return list(
        db.scalars(
            select(ServicioMedico).order_by(ServicioMedico.nombre.asc(), ServicioMedico.id.asc())
        ).all()
    )


def listar_festivos_anio(
    db: Session, anio: int, *, incluir_inactivos: bool = False
) -> list[Festivo]:
    """Festivos del año; usa rango sobre la clave primaria `fecha`."""
    consulta = select(Festivo).where(
        Festivo.fecha >= date(anio, 1, 1),
        Festivo.fecha <= date(anio, 12, 31),
    )
    if not incluir_inactivos:
        consulta = consulta.where(Festivo.activo.is_(True))
    return list(db.scalars(consulta.order_by(Festivo.fecha.asc())).all())


def fechas_festivos_activos_anio(db: Session, anio: int) -> set[date]:
    filas = db.scalars(
        select(Festivo.fecha).where(
            Festivo.fecha >= date(anio, 1, 1),
            Festivo.fecha <= date(anio, 12, 31),
            Festivo.activo.is_(True),
        )
    ).all()
    return set(filas)
