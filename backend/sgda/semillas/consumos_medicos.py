"""Semillas de `consumos_medicos` (P7): marcaciones y comidas sintéticas del mes del
prototipo (`2026-12`) para desbloquear pruebas de P8, P9 y P10 [LT 13.6], [guía P7 T4].

Siembra al menos:
- 1 comida **liquidable** (`dentro` + marcación enlazada),
- 1 comida **sin marcación** (`dentro` + `marcacion_id = NULL`, dispara `diferencia_biometrico`),
- 1 comida **sin convenio** (`sin_convenio`, dispara `comida_sin_convenio`),
- 1 comida **sobre límite** (`sobre_limite`, dispara `comida_sobre_limite`),
- 1 marcación **fuera de franja** (`franja_id = NULL`, para probar S-41 / CL-12 en P9).

Idempotente por clave natural: correrla dos veces no duplica ni pisa nada.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.consumos_medicos.modelos import ComidaMedico, Marcacion
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

MES_PROTOTIPO = date(2026, 12, 1)


def _franja_almuerzo_medicos(db: Session) -> int | None:
    franjas = parametros_servicio.obtener_franjas_del_dia(db, date(2026, 12, 7))
    for f in franjas:
        if (
            f.get("aplica_a") in ("medicos", "ambos")
            and str(f.get("nombre", "")).lower() == "almuerzo"
        ):
            return int(f["id"])
    return None


def _menu_almuerzo_medico(db: Session, franja_id: int) -> int | None:
    menus = parametros_servicio.obtener_menus_medicos_franja(db, franja_id, date(2026, 12, 7))
    normales = [m for m in menus if "vegetarian" not in str(m.get("nombre", "")).lower()]
    if normales:
        return int(normales[0]["id"])
    return int(menus[0]["id"]) if menus else None


def sembrar(ctx: Contexto) -> None:
    ahora = ahora_utc().replace(tzinfo=None)
    franja_alm = _franja_almuerzo_medicos(ctx.db)
    if franja_alm is None:
        return
    menu_alm = _menu_almuerzo_medico(ctx.db, franja_alm)
    if menu_alm is None:
        return

    # Médicos sintéticos creados por `semillas/convenios.py`:
    # - 1030405060 (ANDRÉS FELIPE RAMOS): cupo almuerzo = 2 (vigente) → 2 dentro + 1 sobre_limite
    # - 1050607080 (DIEGO FERNANDO RUIZ): convenio terminado → sin_convenio
    med_cupo_bajo = convenios_servicio.buscar_medico_por_documento(ctx.db, "1030405060")
    med_terminado = convenios_servicio.buscar_medico_por_documento(ctx.db, "1050607080")
    if med_cupo_bajo is None or med_terminado is None:
        return

    mid_bajo = int(med_cupo_bajo["id"])
    mid_term = int(med_terminado["id"])
    conv_bajo = convenios_servicio.obtener_convenio_mes(ctx.db, mid_bajo, MES_PROTOTIPO)
    conv_bajo_id = int(conv_bajo["id"]) if conv_bajo is not None else None

    # Carga biométrica semilla para respaldar FK `marcacion.fila_carga_id`.
    periodo_dic = parametros_servicio.periodo_de_fecha(ctx.db, MES_PROTOTIPO)
    carga, _ = crear_si_falta(
        ctx,
        Carga,
        {"tipo": "biometrico", "motivo": "Semilla biométrico P7"},
        {
            "cargada_por": ID_SISTEMA,
            "cargada_en": datetime(2026, 12, 10, 18, 0, 0),
            "periodo_id": periodo_dic.id if periodo_dic is not None else None,
            "tardia": False,
            "filas_leidas": 2,
            "filas_validas": 2,
            "filas_con_error": 0,
            "filas_novedad": 0,
            "estado": "incluida",
            "version": 1,
        },
    )

    fila_1, _ = crear_si_falta(
        ctx,
        FilaCarga,
        {"carga_id": carga.id, "numero_fila": 1},
        {
            "datos_originales": {"documento": "1030405060", "fecha_hora": "2026-12-01T12:25:00"},
            "estado": "incluida",
            "medico_id": mid_bajo,
            "fecha": date(2026, 12, 1),
            "franja_id": franja_alm,
            "resultado": "nuevo",
        },
    )
    fila_2, _ = crear_si_falta(
        ctx,
        FilaCarga,
        {"carga_id": carga.id, "numero_fila": 2},
        {
            "datos_originales": {"documento": "1030405060", "fecha_hora": "2026-12-02T11:45:00"},
            "estado": "incluida",
            "medico_id": mid_bajo,
            "fecha": date(2026, 12, 2),
            "franja_id": None,
            "resultado": "nuevo",
        },
    )

    # 1) Marcación dentro de horario (Almuerzo 2026-12-01 12:25 Bogotá = 17:25 UTC)
    marc_ok, _ = crear_si_falta(
        ctx,
        Marcacion,
        {"medico_id": mid_bajo, "marcada_en": datetime(2026, 12, 1, 17, 25, 0)},
        {
            "fecha": date(2026, 12, 1),
            "franja_id": franja_alm,
            "fila_carga_id": fila_1.id,
        },
    )

    # 2) Marcación fuera de franja (2026-12-02 11:45 Bogotá = 16:45 UTC → franja_id = NULL, S-41)
    crear_si_falta(
        ctx,
        Marcacion,
        {"medico_id": mid_bajo, "marcada_en": datetime(2026, 12, 2, 16, 45, 0)},
        {
            "fecha": date(2026, 12, 2),
            "franja_id": None,
            "fila_carga_id": fila_2.id,
        },
    )

    # 3) Comida liquidable: 2026-12-01 (dentro + marc_ok → liquidable=True)
    crear_si_falta(
        ctx,
        ComidaMedico,
        {"medico_id": mid_bajo, "fecha": date(2026, 12, 1), "franja_id": franja_alm},
        {
            "menu_dieta_id": menu_alm,
            "menu_de_convenio": True,
            "origen": "sistema",
            "fila_carga_id": None,
            "convenio_id": conv_bajo_id,
            "estado_convenio": "dentro",
            "marcacion_id": marc_ok.id,
            "registrada_por": ID_SISTEMA,
            "registrada_en": ahora,
            "version": 1,
        },
    )

    # 4) Comida sin marcación: 2026-12-02 (dentro + marcacion_id=None → diferencia_biometrico)
    crear_si_falta(
        ctx,
        ComidaMedico,
        {"medico_id": mid_bajo, "fecha": date(2026, 12, 2), "franja_id": franja_alm},
        {
            "menu_dieta_id": menu_alm,
            "menu_de_convenio": True,
            "origen": "sistema",
            "fila_carga_id": None,
            "convenio_id": conv_bajo_id,
            "estado_convenio": "dentro",
            "marcacion_id": None,
            "registrada_por": ID_SISTEMA,
            "registrada_en": ahora,
            "version": 1,
        },
    )

    # 5) Comida sobre límite: 2026-12-03 (3ra hábil sobre cupo=2 → sobre_limite)
    crear_si_falta(
        ctx,
        ComidaMedico,
        {"medico_id": mid_bajo, "fecha": date(2026, 12, 3), "franja_id": franja_alm},
        {
            "menu_dieta_id": menu_alm,
            "menu_de_convenio": True,
            "origen": "sistema",
            "fila_carga_id": None,
            "convenio_id": conv_bajo_id,
            "estado_convenio": "sobre_limite",
            "marcacion_id": None,
            "registrada_por": ID_SISTEMA,
            "registrada_en": ahora,
            "version": 1,
        },
    )

    # 6) Comida sin convenio: 2026-12-01 (convenio terminado → sin_convenio)
    crear_si_falta(
        ctx,
        ComidaMedico,
        {"medico_id": mid_term, "fecha": date(2026, 12, 1), "franja_id": franja_alm},
        {
            "menu_dieta_id": menu_alm,
            "menu_de_convenio": False,
            "origen": "sistema",
            "fila_carga_id": None,
            "convenio_id": None,
            "estado_convenio": "sin_convenio",
            "marcacion_id": None,
            "registrada_por": ID_SISTEMA,
            "registrada_en": ahora,
            "version": 1,
        },
    )


def _ya_aplicado(db: Session) -> bool:
    return db.execute(select(ComidaMedico.id).limit(1)).scalar_one_or_none() is not None


registrar_grupo(
    "consumos_medicos",
    sembrar,
    depende_de=("parametros", "convenios"),
    ya_aplicado=_ya_aplicado,
)
