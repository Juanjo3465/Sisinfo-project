"""Semillas de `core`: parámetros del sistema y tareas programadas [MD 14], [T14],
[T15], [guía B1 T20]."""

from __future__ import annotations

from datetime import time

from sqlalchemy import select

from sgda.core.modelos import ParametroSistema, TareaProgramada
from sgda.core.tareas import _proxima
from sgda.core.tiempo import ahora_utc
from sgda.semillas import Contexto, crear_si_falta, registrar_grupo

# clave, valor inicial, tipo, permiso_edicion [API 2], [SUP S-16], [SUP S-27].
_PARAMETROS = (
    ("sesion_inactividad_min", "10", "entero", "configuracion.editar_sesion"),
    ("peticiones_antelacion_min", "30", "entero", "configuracion.editar_nutricion"),
    ("muchas_peticiones_umbral", "3", "entero", "configuracion.editar_nutricion"),
    ("peticiones_plazo_entrega_min", "30", "entero", "configuracion.editar_hoteleria"),
    ("periodo_duracion_predeterminada", "mensual", "texto", "configuracion.editar_hoteleria"),
)

# nombre, cada ('minuto'|'diario'), hora local de Bogotá (solo diarias) [MD 14], [T14].
_TAREAS = (
    ("marcar_versiones_definitivas", "minuto", None),
    ("revisar_limites_envio", "minuto", None),
    ("cerrar_periodos", "diario", time(0, 5)),
    ("vigilar_transacciones", "minuto", None),
    ("depurar_tecnicas", "diario", time(3, 0)),
)


def sembrar(ctx: Contexto) -> None:
    ahora = ahora_utc()
    for clave, valor, tipo, permiso in _PARAMETROS:
        # El valor es configurable: crear si falta, NUNCA pisar lo que TI editó.
        crear_si_falta(
            ctx,
            ParametroSistema,
            {"clave": clave},
            {"valor": valor, "tipo": tipo, "permiso_edicion": permiso, "version": 1},
        )
    for nombre, cada, hora in _TAREAS:
        # Crear si falta; su proxima_en la maneja el despachador, se fija solo aquí.
        crear_si_falta(
            ctx,
            TareaProgramada,
            {"nombre": nombre},
            {"cada": cada, "hora": hora, "proxima_en": _proxima(cada, hora, ahora)},
        )


def _ya_aplicado(db) -> bool:
    return (
        db.execute(select(ParametroSistema).filter_by(clave="sesion_inactividad_min")).first()
        is not None
    )


registrar_grupo("core", sembrar, ya_aplicado=_ya_aplicado)
