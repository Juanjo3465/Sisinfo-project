"""Semillas de `reportes` (P11) [LT 13.6], [guía P11 T3].

Fuera de producción, deja la foto «actual» de desempeño del periodo abierto que
siembra `parametros` (el del mes en curso del contrato del prototipo), para que el
Historial de reportes no arranque vacío. Las cifras se calculan con el mismo
servicio que usa `GET /reportes/desempeno` (sin datos inventados): con los puertos
sin conectar salen en `null` y con `fuentes_pendientes`.

Idempotente: si el periodo ya tiene alguna foto de desempeño no hace nada, ni
siquiera refrescar la actual (correrla dos veces no cambia nada).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.modulos.reportes import dominio
from sgda.modulos.reportes import servicio as reportes_servicio
from sgda.modulos.reportes.modelos import Reporte
from sgda.semillas import Contexto, registrar_grupo


def sembrar(ctx: Contexto) -> None:
    if ctx.entorno == "produccion":
        return
    periodo = parametros_servicio.periodo_de_fecha(ctx.db, parametros_servicio.fecha_hoy())
    if periodo is None or periodo.estado not in dominio.ESTADOS_FOTO_ACTUAL:
        return
    ya_hay = ctx.db.execute(
        select(Reporte.id)
        .where(Reporte.periodo_id == periodo.id, Reporte.tipo == reportes_servicio.TIPO_DESEMPENO)
        .limit(1)
    ).first()
    if ya_hay is not None:
        return
    rango = reportes_servicio.RangoReporte(periodo.desde, periodo.hasta, periodo.id, periodo.estado)
    reportes_servicio.guardar_foto(
        ctx.db,
        rango,
        reportes_servicio.calcular_desempeno(ctx.db, rango),
        dominio.MOMENTO_ACTUAL,
        generado_por=None,
    )
    ctx.creados += 1


def _ya_aplicado(db: Session) -> bool:
    return db.execute(select(Reporte.id).limit(1)).first() is not None


registrar_grupo("reportes", sembrar, depende_de=("parametros",), ya_aplicado=_ya_aplicado)
