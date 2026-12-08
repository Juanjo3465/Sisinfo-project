"""Semillas de cierre (paquete P9) [guía P9 T4], [PLAN «Qué necesita cada paquete»].

Crea un periodo semilla en estado `en_revision` con una novedad de cada uno de los 8
tipos y un ajuste de ejemplo, para que P10/P11 y las pruebas manuales tengan datos.
Idempotente por clave natural: correrla dos veces no duplica. Depende de
`parametros` (usa su contrato semilla).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from sgda.modulos.cierre import dominio
from sgda.modulos.cierre.modelos import Ajuste, Novedad, NovedadDestino
from sgda.modulos.parametros.modelos import Contrato, Periodo
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

# Periodo semilla en revisión: octubre 2026 (anterior al periodo inicial abierto).
_PERIODO_DESDE = date(2026, 10, 1)
_PERIODO_HASTA = date(2026, 10, 31)
_FECHA_SERVICIO = date(2026, 10, 15)


def _contrato_id(ctx: Contexto) -> int | None:
    contrato = ctx.db.execute(select(Contrato).filter_by(numero="2026-2030")).scalar_one_or_none()
    return contrato.id if contrato is not None else None


def _periodo_revision(ctx: Contexto, contrato_id: int) -> Periodo:
    periodo, _ = crear_si_falta(
        ctx,
        Periodo,
        {"contrato_id": contrato_id, "desde": _PERIODO_DESDE, "hasta": _PERIODO_HASTA},
        {
            "nombre": "Octubre 2026",
            "tipo": "mensual",
            "estado": "en_revision",
            "cierre_forma": "automatico",
            "version": 1,
        },
    )
    ctx.db.flush()
    return periodo


def _novedad(ctx: Contexto, periodo_id: int, tipo: str) -> Novedad:
    clave = dominio.clave_novedad(tipo, _FECHA_SERVICIO, tipo)
    novedad, creada = crear_si_falta(
        ctx,
        Novedad,
        {"periodo_id": periodo_id, "clave": clave},
        {
            "tipo": tipo,
            "momento": dominio.MOMENTO_POR_TIPO[tipo],
            "origen": dominio.ORIGEN_POR_TIPO[tipo],
            "fecha_servicio": _FECHA_SERVICIO,
            "que_paso": f"Novedad de ejemplo: {tipo}.",
            "registros_afectados": 1,
            "valor_en_juego": Decimal("18400.00"),
            "estado": "abierta",
            "detectada_en": _FECHA_SERVICIO,
            "version": 1,
        },
    )
    ctx.db.flush()
    if creada:
        for rol in dominio.destinos_de(tipo):
            ctx.db.add(NovedadDestino(novedad_id=novedad.id, rol_codigo=rol))
        ctx.creados += 1
    return novedad


def _ajuste_ejemplo(ctx: Contexto, periodo_id: int) -> None:
    existe = ctx.db.execute(
        select(Ajuste).filter_by(periodo_id=periodo_id, accion="valor")
    ).scalar_one_or_none()
    if existe is not None:
        return
    from sgda.core.tiempo import ahora_utc

    ctx.db.add(
        Ajuste(
            periodo_id=periodo_id,
            novedad_id=None,
            accion="valor",
            concepto="otro",
            observacion="Ajuste de ejemplo (semilla P9).",
            registros=0,
            valor=Decimal("50000.00000"),
            registrado_por=ID_SISTEMA,
            registrado_en=ahora_utc().replace(tzinfo=None),
        )
    )
    ctx.creados += 1
    ctx.db.flush()


def sembrar(ctx: Contexto) -> None:
    contrato_id = _contrato_id(ctx)
    if contrato_id is None:
        return  # sin contrato de parámetros no hay dónde colgar el periodo
    periodo = _periodo_revision(ctx, contrato_id)
    for tipo in sorted(dominio.TIPOS):
        _novedad(ctx, periodo.id, tipo)
    _ajuste_ejemplo(ctx, periodo.id)


def _ya_aplicado(db) -> bool:
    return (
        db.execute(select(Periodo).filter_by(desde=_PERIODO_DESDE, hasta=_PERIODO_HASTA)).first()
        is not None
    )


registrar_grupo("cierre", sembrar, depende_de=("parametros",), ya_aplicado=_ya_aplicado)
