"""Consultas SQLAlchemy de `consumos_medicos` [MD 11], [LT 9.4]."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import date

from sqlalchemy import Select, exists, select
from sqlalchemy.orm import Session

from sgda.modulos.consumos_medicos.modelos import CambioComida, ComidaMedico, Marcacion


def obtener_comida(db: Session, comida_id: int) -> ComidaMedico | None:
    return db.get(ComidaMedico, comida_id)


def obtener_comida_por_clave(
    db: Session, medico_id: int, fecha: date, franja_id: int
) -> ComidaMedico | None:
    return db.scalar(
        select(ComidaMedico).where(
            ComidaMedico.medico_id == medico_id,
            ComidaMedico.fecha == fecha,
            ComidaMedico.franja_id == franja_id,
        )
    )


def consulta_comidas(
    desde: date,
    hasta: date,
    *,
    medico_id: int | None = None,
    medico_ids: Sequence[int] | None = None,
    franja_id: int | None = None,
    origen: str | None = None,
    estado_convenio: str | None = None,
    menu_de_convenio: bool | None = None,
    con_marcacion: bool | None = None,
    liquidable: bool | None = None,
) -> Select[tuple[ComidaMedico]]:
    """Consulta paginable de `comida_medico`; aprovecha índices `fecha_franja` y `medico_fecha`."""
    consulta = select(ComidaMedico).where(
        ComidaMedico.fecha >= desde,
        ComidaMedico.fecha <= hasta,
    )
    if medico_id is not None:
        consulta = consulta.where(ComidaMedico.medico_id == medico_id)
    if medico_ids is not None:
        consulta = consulta.where(ComidaMedico.medico_id.in_(set(medico_ids)))
    if franja_id is not None:
        consulta = consulta.where(ComidaMedico.franja_id == franja_id)
    if origen is not None:
        consulta = consulta.where(ComidaMedico.origen == origen)
    if estado_convenio is not None:
        consulta = consulta.where(ComidaMedico.estado_convenio == estado_convenio)
    if menu_de_convenio is not None:
        consulta = consulta.where(ComidaMedico.menu_de_convenio.is_(menu_de_convenio))
    if con_marcacion is True:
        consulta = consulta.where(ComidaMedico.marcacion_id.is_not(None))
    elif con_marcacion is False:
        consulta = consulta.where(ComidaMedico.marcacion_id.is_(None))
    if liquidable is not None:
        consulta = consulta.where(ComidaMedico.liquidable.is_(liquidable))
    return consulta.order_by(ComidaMedico.fecha.desc(), ComidaMedico.id.desc())


def consulta_marcaciones(
    desde: date,
    hasta: date,
    *,
    medico_id: int | None = None,
    medico_ids: Sequence[int] | None = None,
    con_comida: bool | None = None,
) -> Select[tuple[Marcacion]]:
    """Consulta paginable de `marcacion`; aprovecha índice `fecha_medico`."""
    consulta = select(Marcacion).where(
        Marcacion.fecha >= desde,
        Marcacion.fecha <= hasta,
    )
    if medico_id is not None:
        consulta = consulta.where(Marcacion.medico_id == medico_id)
    if medico_ids is not None:
        consulta = consulta.where(Marcacion.medico_id.in_(set(medico_ids)))
    if con_comida is not None:
        tiene_comida = exists(
            select(ComidaMedico.id).where(ComidaMedico.marcacion_id == Marcacion.id)
        )
        consulta = consulta.where(tiene_comida if con_comida else ~tiene_comida)
    return consulta.order_by(
        Marcacion.fecha.desc(), Marcacion.marcada_en.desc(), Marcacion.id.desc()
    )


def comidas_de_medico_en_rango(
    db: Session,
    medico_id: int,
    desde: date,
    hasta: date,
    *,
    franja_id: int | None = None,
    excluir_id: int | None = None,
    bloquear: bool = False,
    incluir_anuladas: bool = False,
) -> list[ComidaMedico]:
    """Comidas de un médico en `[desde, hasta]` en orden `(fecha ASC, id ASC)`."""
    consulta = select(ComidaMedico).where(
        ComidaMedico.medico_id == medico_id,
        ComidaMedico.fecha >= desde,
        ComidaMedico.fecha <= hasta,
    )
    if not incluir_anuladas:
        consulta = consulta.where(ComidaMedico.anulada.is_(False))
    if franja_id is not None:
        consulta = consulta.where(ComidaMedico.franja_id == franja_id)
    if excluir_id is not None:
        consulta = consulta.where(ComidaMedico.id != excluir_id)
    consulta = consulta.order_by(ComidaMedico.fecha.asc(), ComidaMedico.id.asc())
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.scalars(consulta).all())


def comidas_por_ids(
    db: Session,
    comida_ids: Sequence[int],
    *,
    bloquear: bool = False,
) -> list[ComidaMedico]:
    """Comidas indicadas en orden determinista `(fecha ASC, id ASC)`, opcionalmente con
    `FOR UPDATE` (evita bloquear comidas congeladas de periodos `aprobado`/`cerrando`)."""
    ids = sorted(set(comida_ids))
    if not ids:
        return []
    consulta = (
        select(ComidaMedico)
        .where(ComidaMedico.id.in_(ids))
        .order_by(ComidaMedico.fecha.asc(), ComidaMedico.id.asc())
    )
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.scalars(consulta).all())


def comidas_habiles_usadas_por_medicos(
    db: Session,
    desde: date,
    hasta: date,
    medico_ids: Sequence[int],
    festivos: Collection[date],
) -> dict[int, dict[int, int]]:
    """Mapa `medico_id -> {franja_id: comidas_en_dias_habiles}` dentro de `[desde, hasta]`."""
    if not medico_ids:
        return {}
    filas = db.execute(
        select(ComidaMedico.medico_id, ComidaMedico.franja_id, ComidaMedico.fecha).where(
            ComidaMedico.medico_id.in_(set(medico_ids)),
            ComidaMedico.fecha >= desde,
            ComidaMedico.fecha <= hasta,
            ComidaMedico.anulada.is_(False),
        )
    ).all()
    resultado: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    festivos_set = set(festivos)
    for mid, fid, fecha in filas:
        if fecha.weekday() < 5 and fecha not in festivos_set:
            resultado[int(mid)][int(fid)] += 1
    return {mid: dict(franjas) for mid, franjas in resultado.items()}


def buscar_marcacion_libre(
    db: Session,
    medico_id: int,
    fecha: date,
    franja_id: int,
    *,
    excluir_comida_id: int | None = None,
) -> Marcacion | None:
    """Primera marcación libre (`marcada_en ASC, id ASC`) para la clave [CL-02, CL-03]."""
    condicion_ocupada = ComidaMedico.marcacion_id == Marcacion.id
    if excluir_comida_id is not None:
        condicion_ocupada = condicion_ocupada & (ComidaMedico.id != excluir_comida_id)
    ocupada = exists(select(ComidaMedico.id).where(condicion_ocupada))
    return db.scalar(
        select(Marcacion)
        .where(
            Marcacion.medico_id == medico_id,
            Marcacion.fecha == fecha,
            Marcacion.franja_id == franja_id,
            ~ocupada,
        )
        .order_by(Marcacion.marcada_en.asc(), Marcacion.id.asc())
        .limit(1)
    )


def marcaciones_por_ids(db: Session, marcacion_ids: Sequence[int]) -> dict[int, Marcacion]:
    if not marcacion_ids:
        return {}
    filas = db.scalars(select(Marcacion).where(Marcacion.id.in_(set(marcacion_ids)))).all()
    return {m.id: m for m in filas}


def comidas_por_marcacion_ids(db: Session, marcacion_ids: Sequence[int]) -> dict[int, ComidaMedico]:
    if not marcacion_ids:
        return {}
    filas = db.scalars(
        select(ComidaMedico).where(ComidaMedico.marcacion_id.in_(set(marcacion_ids)))
    ).all()
    return {c.marcacion_id: c for c in filas if c.marcacion_id is not None}


def cambios_de_comida(db: Session, comida_id: int) -> list[CambioComida]:
    return list(
        db.scalars(
            select(CambioComida)
            .where(CambioComida.comida_medico_id == comida_id)
            .order_by(CambioComida.en.desc(), CambioComida.id.desc())
        ).all()
    )


def existe_marcacion(db: Session, medico_id: int, marcada_en) -> bool:
    return (
        db.scalar(
            select(Marcacion.id).where(
                Marcacion.medico_id == medico_id,
                Marcacion.marcada_en == marcada_en,
            )
        )
        is not None
    )


def obtener_comida_sin_marcacion(
    db: Session, medico_id: int, fecha: date, franja_id: int
) -> ComidaMedico | None:
    """Comida de médico activa (no anulada) sin marcación enlazada para la clave [CL-02]."""
    return db.scalar(
        select(ComidaMedico)
        .where(
            ComidaMedico.medico_id == medico_id,
            ComidaMedico.fecha == fecha,
            ComidaMedico.franja_id == franja_id,
            ComidaMedico.marcacion_id.is_(None),
            ComidaMedico.anulada.is_(False),
        )
        .with_for_update()
    )


def medicos_con_comidas_en_rango(db: Session, desde: date, hasta: date) -> list[int]:
    """IDs distintos de médicos con comidas activas registradas en `[desde, hasta]`, ordenados."""
    filas = db.scalars(
        select(ComidaMedico.medico_id)
        .where(
            ComidaMedico.fecha >= desde,
            ComidaMedico.fecha <= hasta,
            ComidaMedico.anulada.is_(False),
        )
        .distinct()
        .order_by(ComidaMedico.medico_id.asc())
    ).all()
    return [int(mid) for mid in filas]


def comidas_en_rango(
    db: Session, desde: date, hasta: date, *, incluir_anuladas: bool = False
) -> list[ComidaMedico]:
    """Todas las comidas del periodo `[desde, hasta]` en orden determinista (para P9)."""
    consulta = select(ComidaMedico).where(
        ComidaMedico.fecha >= desde,
        ComidaMedico.fecha <= hasta,
    )
    if not incluir_anuladas:
        consulta = consulta.where(ComidaMedico.anulada.is_(False))
    return list(
        db.scalars(consulta.order_by(ComidaMedico.fecha.asc(), ComidaMedico.id.asc())).all()
    )


def marcaciones_sin_comida_en_rango(
    db: Session, desde: date, hasta: date, *, medico_id: int | None = None
) -> list[Marcacion]:
    """Marcaciones sin `comida_medico` en `[desde, hasta]` (incl. `franja_id = NULL`)."""
    ocupada = exists(select(ComidaMedico.id).where(ComidaMedico.marcacion_id == Marcacion.id))
    consulta = select(Marcacion).where(
        Marcacion.fecha >= desde,
        Marcacion.fecha <= hasta,
        ~ocupada,
    )
    if medico_id is not None:
        consulta = consulta.where(Marcacion.medico_id == medico_id)
    return list(
        db.scalars(
            consulta.order_by(Marcacion.fecha.asc(), Marcacion.marcada_en.asc(), Marcacion.id.asc())
        ).all()
    )


def obtener_marcacion_bloqueada(db: Session, marcacion_id: int) -> Marcacion | None:
    return db.scalar(select(Marcacion).where(Marcacion.id == marcacion_id).with_for_update())


def marcacion_esta_enlazada(
    db: Session, marcacion_id: int, *, excluir_comida_id: int | None = None
) -> bool:
    consulta = select(ComidaMedico.id).where(ComidaMedico.marcacion_id == marcacion_id)
    if excluir_comida_id is not None:
        consulta = consulta.where(ComidaMedico.id != excluir_comida_id)
    return db.scalar(consulta) is not None
