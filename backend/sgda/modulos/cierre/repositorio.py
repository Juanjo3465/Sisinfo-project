"""Acceso a datos de `cierre` (P9): novedades, destinos, seguimientos y ajustes.

Consultas puras de lectura/escritura sobre las tablas de `cierre/modelos.py`. La
transacción la maneja el caso de uso que llama (`@caso_de_uso`); aquí no se abre ni
se confirma ninguna.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from sgda.modulos.cierre.modelos import (
    Ajuste,
    Novedad,
    NovedadDestino,
    SeguimientoNovedad,
)

# --- Novedades ------------------------------------------------------------------


def novedad_por_clave(db: Session, periodo_id: int, clave: str) -> Novedad | None:
    """Busca una novedad por su clave única `(periodo_id, clave)` (idempotencia)."""
    return db.execute(
        select(Novedad).where(Novedad.periodo_id == periodo_id, Novedad.clave == clave)
    ).scalar_one_or_none()


def conteo_novedades_abiertas(db: Session, periodo_id: int) -> tuple[int, dict[str, int]]:
    """Total y desglose por tipo de las novedades abiertas de un periodo (CL-08)."""
    filas = db.execute(
        select(Novedad.tipo, func.count())
        .where(Novedad.periodo_id == periodo_id, Novedad.estado == "abierta")
        .group_by(Novedad.tipo)
    ).all()
    por_tipo = {tipo: int(n) for tipo, n in filas}
    return sum(por_tipo.values()), por_tipo


def cargas_tardias_del_periodo(db: Session, periodo_id: int) -> list[dict]:
    """Agrupa por carga tardía cuántas novedades cerró y cuántas creó (D3).

    `novedades_cerradas`: por `cerrada_por_carga_id`; `novedades_nuevas`: por
    `detectada_por_carga_id`. Devuelve `[{carga_id, novedades_cerradas, novedades_nuevas}]`
    (el servicio enriquece con el nombre de archivo vía `cargas.servicio`)."""
    cerradas = db.execute(
        select(Novedad.cerrada_por_carga_id, func.count())
        .where(Novedad.periodo_id == periodo_id, Novedad.cerrada_por_carga_id.is_not(None))
        .group_by(Novedad.cerrada_por_carga_id)
    ).all()
    nuevas = db.execute(
        select(Novedad.detectada_por_carga_id, func.count())
        .where(Novedad.periodo_id == periodo_id, Novedad.detectada_por_carga_id.is_not(None))
        .group_by(Novedad.detectada_por_carga_id)
    ).all()
    acum: dict[int, dict[str, int]] = defaultdict(
        lambda: {"novedades_cerradas": 0, "novedades_nuevas": 0}
    )
    for carga_id, n in cerradas:
        acum[int(carga_id)]["novedades_cerradas"] = int(n)
    for carga_id, n in nuevas:
        acum[int(carga_id)]["novedades_nuevas"] = int(n)
    return [{"carga_id": cid, **vals} for cid, vals in sorted(acum.items())]


def consulta_novedades(
    db: Session,
    rol_base: str,
    *,
    periodo_id: int | None,
    tipo: str | None,
    momento: str | None,
    estado: str | None,
    servicio_id: int | None,
    desde: date | None,
    hasta: date | None,
) -> Select:
    """Consulta ordenada de la bandeja, filtrada al `rol_base` destino (CL-11).

    Une con `novedad_destino` para que cada rol solo vea lo suyo. El orden estable
    (`fecha_servicio` desc, `id` desc) usa el índice `(fecha_servicio, estado)`."""
    consulta = (
        select(Novedad)
        .join(NovedadDestino, NovedadDestino.novedad_id == Novedad.id)
        .where(NovedadDestino.rol_codigo == rol_base)
    )
    if periodo_id is not None:
        consulta = consulta.where(Novedad.periodo_id == periodo_id)
    if tipo is not None:
        consulta = consulta.where(Novedad.tipo == tipo)
    if momento is not None:
        consulta = consulta.where(Novedad.momento == momento)
    if estado is not None:
        consulta = consulta.where(Novedad.estado == estado)
    if servicio_id is not None:
        consulta = consulta.where(Novedad.servicio_id == servicio_id)
    if desde is not None:
        consulta = consulta.where(Novedad.fecha_servicio >= desde)
    if hasta is not None:
        consulta = consulta.where(Novedad.fecha_servicio <= hasta)
    return consulta.order_by(Novedad.fecha_servicio.desc(), Novedad.id.desc())


def destinos_de_novedad(db: Session, novedad_id: int) -> set[str]:
    """Roles base que reciben una novedad (para validar acceso al detalle)."""
    filas = db.execute(
        select(NovedadDestino.rol_codigo).where(NovedadDestino.novedad_id == novedad_id)
    ).scalars()
    return set(filas)


def seguimientos_de(db: Session, novedad_id: int) -> list[SeguimientoNovedad]:
    return list(
        db.execute(
            select(SeguimientoNovedad)
            .where(SeguimientoNovedad.novedad_id == novedad_id)
            .order_by(SeguimientoNovedad.en.asc(), SeguimientoNovedad.id.asc())
        ).scalars()
    )


# --- Ajustes --------------------------------------------------------------------


def consulta_ajustes_de_periodo(periodo_id: int) -> Select:
    """Consulta paginable de ajustes de un periodo, del más reciente al más antiguo."""
    return (
        select(Ajuste)
        .where(Ajuste.periodo_id == periodo_id)
        .order_by(Ajuste.registrado_en.desc(), Ajuste.id.desc())
    )


def ajustes_de_periodo(db: Session, periodo_id: int) -> list[Ajuste]:
    return list(db.execute(consulta_ajustes_de_periodo(periodo_id)).scalars())


__all__ = [
    "ajustes_de_periodo",
    "cargas_tardias_del_periodo",
    "consulta_ajustes_de_periodo",
    "consulta_novedades",
    "conteo_novedades_abiertas",
    "destinos_de_novedad",
    "novedad_por_clave",
    "seguimientos_de",
]


def novedades_por_tipos_en_rango(
    db: Session, periodo_id: int, tipos: tuple[str, ...], desde: date, hasta: date
) -> list[Novedad]:
    """Novedades de esos tipos con fecha de servicio en `[desde, hasta]` (revisión de
    datos tardíos). Usa el índice `periodo_estado_tipo` y la fecha."""
    return list(
        db.scalars(
            select(Novedad)
            .where(
                Novedad.periodo_id == periodo_id,
                Novedad.tipo.in_(tipos),
                Novedad.fecha_servicio.between(desde, hasta),
            )
            .order_by(Novedad.id)
        )
    )
