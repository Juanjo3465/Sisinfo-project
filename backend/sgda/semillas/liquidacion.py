"""Semillas de `liquidacion` (P10): `servicio_prestado` de las comidas sintéticas de P7
[LT 13.6], [guía P10 T4].

No inserta filas a mano: recorre las comidas que sembró `consumos_medicos` y las pasa por el
mismo código que usa el manejador de eventos (`actualizacion.aplicar_comida`). Así las semillas
prueban el camino real y quedan filas liquidables y no liquidables (sin marcación, sin convenio,
sobre límite) para P10 y P11.

Las dietas y los adicionales (P4/P5) se siembran cuando esos paquetes estén en `main`: sus filas
exigen `dieta_programada` y `peticion_extra` reales.

Idempotente: el `upsert` por `clave_origen` no duplica; una segunda corrida no crea nada.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.liquidacion import actualizacion
from sgda.modulos.liquidacion.modelos import ServicioPrestado
from sgda.semillas import Contexto, registrar_grupo

_log = logging.getLogger("sgda.semillas")


def sembrar(ctx: Contexto) -> None:
    comidas = ctx.db.scalars(select(ComidaMedico.id).order_by(ComidaMedico.id)).all()
    for comida_id in comidas:
        try:
            resultado = actualizacion.aplicar_comida(ctx.db, comida_id)
        except actualizacion.SinPrecio as error:
            _log.warning("semilla de liquidación omitida: %s", error)
            continue
        if resultado == "creada":
            ctx.creados += 1


def _ya_aplicado(db: Session) -> bool:
    return db.execute(select(ServicioPrestado.id).limit(1)).first() is not None


registrar_grupo(
    "liquidacion",
    sembrar,
    depende_de=("parametros", "consumos_medicos"),
    ya_aplicado=_ya_aplicado,
)
