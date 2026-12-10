"""Consultas de P8 sobre las tablas de `cierre` (novedades y ajustes) para la Trazabilidad
del registro [API 12]. Archivo propio de P8 para no chocar con `repositorio.py` de P9; solo
lectura."""

from __future__ import annotations

from datetime import date

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle, Novedad

# Novedades con columna propia del registro.
COLUMNA_NOVEDAD = {
    "programacion": Novedad.dieta_programada_id,
    "peticiones": Novedad.peticion_extra_id,
    "comidas": Novedad.comida_medico_id,
}
TIPO_ENVIO_SIN_CONFIRMAR = "envio_sin_confirmar"


def novedades_del_registro(db: Session, fuente: str, registro_id: int) -> list[Novedad]:
    columna = COLUMNA_NOVEDAD.get(fuente)
    if columna is None:
        return []
    return list(db.scalars(select(Novedad).where(columna == registro_id).order_by(Novedad.id)))


def novedades_de_envio(
    db: Session, fecha: date, franja_id: int | None, seccion_id: int
) -> list[Novedad]:
    """`envio_sin_confirmar` no tiene columna del envío: nace por (fecha, franja, sección)
    desde `LIMITE_ENVIO_PASADO` de P5. Usa el índice `fecha_estado`."""
    return list(
        db.scalars(
            select(Novedad)
            .where(
                and_(
                    Novedad.tipo == TIPO_ENVIO_SIN_CONFIRMAR,
                    Novedad.fecha_servicio == fecha,
                    Novedad.franja_id == franja_id,
                    Novedad.seccion_id == seccion_id,
                )
            )
            .order_by(Novedad.id)
        )
    )


def ajustes_del_registro(
    db: Session, tabla: str, registro_id: int
) -> list[tuple[Ajuste, AjusteDetalle]]:
    consulta = (
        select(Ajuste, AjusteDetalle)
        .join(AjusteDetalle, AjusteDetalle.ajuste_id == Ajuste.id)
        .where(AjusteDetalle.tabla == tabla, AjusteDetalle.registro_id == registro_id)
        .order_by(Ajuste.id, AjusteDetalle.id)
    )
    return list(db.execute(consulta).all())
