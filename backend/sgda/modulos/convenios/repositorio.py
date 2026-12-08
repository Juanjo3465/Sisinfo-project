"""Consultas SQLAlchemy de `convenios` [MD 10], [LT 9.4]."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Select, delete, or_, select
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


def _aplicar_filtro_q_medico(consulta: Select, q: str | None) -> Select:
    """Aplica filtro `q` según [API 1.5]: ignora vacío; numérico → documento exacto;
    texto → prefijo sobre nombre_completo (y documento si es alfanumérico)."""
    if not q:
        return consulta
    termino = q.strip()
    if not termino:
        return consulta
    if termino.isdigit():
        return consulta.where(Medico.documento == termino)
    patron = f"{termino}%"
    return consulta.where(
        or_(
            Medico.nombre_completo.ilike(patron),
            Medico.documento.ilike(patron),
        )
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
    consulta = _aplicar_filtro_q_medico(consulta, q)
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


def contar_convenios_vigentes_con_fecha_especial(db: Session, fecha: date) -> int:
    """Cuenta convenios `vigente` que tienen `fecha` registrada en `fecha_especial`."""
    from sqlalchemy import func

    total = db.scalar(
        select(func.count(func.distinct(FechaEspecial.convenio_id)))
        .join(Convenio, Convenio.id == FechaEspecial.convenio_id)
        .where(FechaEspecial.fecha == fecha, Convenio.estado == "vigente")
    )
    return int(total or 0)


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
    consulta = _aplicar_filtro_q_medico(consulta, q)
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


def es_festivo_activo(db: Session, fecha: date) -> bool:
    """Consulta puntual por PK `festivo.fecha` sin cargar todo el año."""
    activo = db.scalar(select(Festivo.activo).where(Festivo.fecha == fecha))
    return bool(activo)


# --- Lecturas con bloqueo y escrituras [guía P6 T2] -----------------------------


def bloquear_convenio(db: Session, convenio_id: int) -> Convenio | None:
    return db.scalars(select(Convenio).where(Convenio.id == convenio_id).with_for_update()).first()


def obtener_convenio_medico_mes(db: Session, medico_id: int, mes: date) -> Convenio | None:
    return db.scalars(
        select(Convenio).where(Convenio.medico_id == medico_id, Convenio.mes == mes)
    ).first()


def bloquear_convenio_medico_mes(db: Session, medico_id: int, mes: date) -> Convenio | None:
    return db.scalars(
        select(Convenio)
        .where(Convenio.medico_id == medico_id, Convenio.mes == mes)
        .with_for_update()
    ).first()


def obtener_medico_por_documento(db: Session, documento: str) -> Medico | None:
    return db.scalars(select(Medico).where(Medico.documento == documento)).first()


def medicos_por_documentos(db: Session, documentos: Sequence[str]) -> dict[str, Medico]:
    limpios = {d.strip() for d in documentos if d and d.strip()}
    if not limpios:
        return {}
    filas = db.scalars(select(Medico).where(Medico.documento.in_(limpios))).all()
    return {m.documento: m for m in filas}


def obtener_servicio_medico(db: Session, servicio_id: int) -> ServicioMedico | None:
    return db.get(ServicioMedico, servicio_id)


def obtener_servicio_medico_por_nombre(db: Session, nombre: str) -> ServicioMedico | None:
    return db.scalars(
        select(ServicioMedico).where(ServicioMedico.nombre_normalizado == nombre.lower())
    ).first()


def bloquear_festivo(db: Session, fecha: date) -> Festivo | None:
    return db.scalars(select(Festivo).where(Festivo.fecha == fecha).with_for_update()).first()


def sincronizar_cupos(db: Session, convenio_id: int, nuevos: dict[int, int]) -> None:
    """Actualiza o inserta `cupo_comida` sin `DELETE`: franjas omitidas pasan a 0 [LT 9.1]."""
    existentes = {
        c.franja_id: c
        for c in db.scalars(select(CupoComida).where(CupoComida.convenio_id == convenio_id)).all()
    }
    for franja_id, cantidad in nuevos.items():
        if franja_id in existentes:
            existentes[franja_id].cantidad = cantidad
        else:
            db.add(CupoComida(convenio_id=convenio_id, franja_id=franja_id, cantidad=cantidad))
    for franja_id, fila in existentes.items():
        if franja_id not in nuevos:
            fila.cantidad = 0


def reemplazar_fechas_especiales(
    db: Session, convenio_id: int, nuevas: set[tuple[date, int]]
) -> None:
    """Reemplaza el conjunto pivote `fecha_especial` de un convenio."""
    existentes = set(
        db.execute(
            select(FechaEspecial.fecha, FechaEspecial.franja_id).where(
                FechaEspecial.convenio_id == convenio_id
            )
        ).all()
    )
    a_quitar = existentes - nuevas
    for fecha, franja_id in a_quitar:
        db.execute(
            delete(FechaEspecial).where(
                FechaEspecial.convenio_id == convenio_id,
                FechaEspecial.fecha == fecha,
                FechaEspecial.franja_id == franja_id,
            )
        )
    for fecha, franja_id in sorted(nuevas - existentes):
        db.add(FechaEspecial(convenio_id=convenio_id, fecha=fecha, franja_id=franja_id))


def listar_convenios_vigentes_mes(
    db: Session, mes: date, *, excluir_medicos: set[int] | None = None, bloquear: bool = False
) -> list[Convenio]:
    """Convenios vigentes de un mes, opcionalmente excluyendo un conjunto de médicos
    (usado por `LectorConvenios` en modo `reemplazar`)."""
    consulta = select(Convenio).where(Convenio.mes == mes, Convenio.estado == "vigente")
    if excluir_medicos:
        consulta = consulta.where(Convenio.medico_id.not_in(excluir_medicos))
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.scalars(consulta.order_by(Convenio.id.asc())).all())


def contar_convenios_mes_por_estado(db: Session, mes: date) -> dict[str, int]:
    from sqlalchemy import func

    filas = db.execute(
        select(Convenio.estado, func.count(Convenio.id))
        .where(Convenio.mes == mes)
        .group_by(Convenio.estado)
    ).all()
    return {str(estado): int(total) for estado, total in filas}


def contar_festivos_activos_anio(db: Session, anio: int) -> int:
    from sqlalchemy import func

    total = db.scalar(
        select(func.count(Festivo.fecha)).where(
            Festivo.fecha >= date(anio, 1, 1),
            Festivo.fecha <= date(anio, 12, 31),
            Festivo.activo.is_(True),
        )
    )
    return int(total or 0)


def ultimos_cambios_convenio(db: Session, limite: int = 5) -> list[CambioConvenio]:
    return list(
        db.scalars(
            select(CambioConvenio)
            .order_by(CambioConvenio.en.desc(), CambioConvenio.id.desc())
            .limit(limite)
        ).all()
    )


def contar_cambios_convenio_mes(db: Session, mes: date) -> int:
    """Conteo total de cambios registrados para convenios del mes indicado."""
    from sqlalchemy import func

    total = db.scalar(
        select(func.count(CambioConvenio.id))
        .join(Convenio, Convenio.id == CambioConvenio.convenio_id)
        .where(Convenio.mes == mes)
    )
    return int(total or 0)


def buscar_medicos(db: Session, q: str | None = None, *, limite: int | None = 50) -> list[Medico]:
    """Busca médicos por documento exacto (si `q` es numérico) o prefijo de nombre/documento.
    Si `limite` es `None`, devuelve todas las coincidencias sin truncar."""
    consulta = _aplicar_filtro_q_medico(select(Medico), q).order_by(
        Medico.nombre_completo.asc(), Medico.id.asc()
    )
    if limite is not None:
        consulta = consulta.limit(limite)
    return list(db.scalars(consulta).all())


def convenios_mes_por_medicos(
    db: Session, mes: date, medico_ids: Sequence[int]
) -> dict[int, Convenio]:
    if not medico_ids:
        return {}
    filas = db.scalars(
        select(Convenio).where(Convenio.mes == mes, Convenio.medico_id.in_(set(medico_ids)))
    ).all()
    return {c.medico_id: c for c in filas}


def fechas_festivos_activos_en_rango(db: Session, desde: date, hasta: date) -> set[date]:
    filas = db.scalars(
        select(Festivo.fecha).where(
            Festivo.fecha >= desde,
            Festivo.fecha <= hasta,
            Festivo.activo.is_(True),
        )
    ).all()
    return set(filas)
