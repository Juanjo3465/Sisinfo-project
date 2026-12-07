"""Pruebas unitarias puras de `consumos_medicos.dominio` (sin BD ni HTTP) [guía P7 T1].

Cubre casos límite CL-01, CL-04, CL-05, CL-06, CL-07 y los supuestos S-01, S-02,
S-06, S-07, S-08, S-40 y S-41.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from sgda.core.errores import DatosInvalidos
from sgda.modulos.consumos_medicos import dominio

# --- Fixtures de datos puros (sintéticos) ---------------------------------------

FRANJA_DESAYUNO = {
    "id": 10,
    "tipo": "normal",
    "nombre": "Desayuno",
    "desde": "06:00",
    "hasta": "08:30",
    "aplica_a": "medicos",
    "orden": 1,
    "activa": True,
}
FRANJA_ALMUERZO = {
    "id": 11,
    "tipo": "normal",
    "nombre": "Almuerzo",
    "desde": "12:00",
    "hasta": "14:30",
    "aplica_a": "medicos",
    "orden": 2,
    "activa": True,
}
FRANJA_COMIDA = {
    "id": 12,
    "tipo": "normal",
    "nombre": "Comida",
    "desde": "17:30",
    "hasta": "19:30",
    "aplica_a": "medicos",
    "orden": 3,
    "activa": True,
}
FRANJA_REFRIGERIO = {
    "id": 13,
    "tipo": "normal",
    "nombre": "Refrigerio",
    "desde": "20:00",
    "hasta": "21:00",
    "aplica_a": "medicos",
    "orden": 4,
    "activa": True,
}
FRANJA_PACIENTES = {
    "id": 20,
    "tipo": "normal",
    "nombre": "Onces",
    "desde": "15:00",
    "hasta": "15:30",
    "aplica_a": "pacientes",
    "orden": 4,
    "activa": True,
}
FRANJA_INTERMEDIA = {
    "id": 21,
    "tipo": "intermedia",
    "nombre": "Media mañana",
    "desde": "08:30",
    "hasta": "12:00",
    "aplica_a": "ambos",
    "orden": 5,
    "activa": True,
}

FRANJAS_MEDICOS = [
    FRANJA_DESAYUNO,
    FRANJA_ALMUERZO,
    FRANJA_COMIDA,
    FRANJA_REFRIGERIO,
    FRANJA_PACIENTES,
    FRANJA_INTERMEDIA,
]

MENU_DESAYUNO = {"id": 100, "categoria": "menu_medico", "nombre": "Desayuno de médicos"}
MENU_ALMUERZO_NORMAL = {"id": 101, "categoria": "menu_medico", "nombre": "Almuerzo de médicos"}
MENU_ALMUERZO_VEG = {
    "id": 102,
    "categoria": "menu_medico",
    "nombre": "Almuerzo de médicos vegetariano",
}
MENU_REFRIGERIO = {"id": 103, "categoria": "menu_medico", "nombre": "Refrigerio de médicos"}
DIETA_PACIENTE = {"id": 200, "categoria": "dieta", "nombre": "Normal"}
ADICIONAL_GELATINA = {"id": 201, "categoria": "adicional", "nombre": "Gelatina sin azúcar"}


def _convenio_vigente(
    *,
    convenio_id: int = 50,
    tipo_menu: str = "normal",
    cupos: dict[int, int] | None = None,
    fechas_especiales: list[tuple[date, int]] | None = None,
    estado: str = "vigente",
) -> dict:
    return {
        "id": convenio_id,
        "medico_id": 7,
        "mes": date(2026, 12, 1),
        "estado": estado,
        "tipo_menu": tipo_menu,
        "cupos": cupos if cupos is not None else {11: 20, 13: 5},
        "fechas_especiales": fechas_especiales or [],
    }


# --- CL-01 · S-01, S-02, S-07: evaluar_estado_convenio --------------------------


def test_cl01_sin_convenio_o_terminado():
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 7), 11, None, es_habil=True, usadas_habiles_mes=0
    ) == ("sin_convenio", None)

    terminado = _convenio_vigente(estado="terminado")
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 7), 11, terminado, es_habil=True, usadas_habiles_mes=0
    ) == ("sin_convenio", None)


def test_cl01_dia_habil_dentro_y_sobre_limite():
    conv = _convenio_vigente(cupos={11: 2})
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 7), 11, conv, es_habil=True, usadas_habiles_mes=0
    ) == ("dentro", 50)
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 9), 11, conv, es_habil=True, usadas_habiles_mes=1
    ) == ("dentro", 50)
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 10), 11, conv, es_habil=True, usadas_habiles_mes=2
    ) == ("sobre_limite", 50)
    # Franja sin cupo (0) en día hábil → sobre_limite
    assert dominio.evaluar_estado_convenio(
        date(2026, 12, 7), 10, conv, es_habil=True, usadas_habiles_mes=0
    ) == ("sobre_limite", 50)


def test_s01_fechas_especiales_se_suman_y_no_consumen_cupo_habil():
    """S-01: 2 almuerzos en días hábiles + 1 sábado con fecha especial = 3 comidas `dentro`."""
    sabado = date(2026, 12, 5)  # sábado
    conv = _convenio_vigente(cupos={11: 2}, fechas_especiales=[(sabado, 11)])
    comidas = [
        {"id": 1, "fecha": date(2026, 12, 1), "franja_id": 11},  # martes hábil (1/2)
        {"id": 2, "fecha": sabado, "franja_id": 11},  # sábado especial (no resta cupo)
        {"id": 3, "fecha": date(2026, 12, 7), "franja_id": 11},  # lunes hábil (2/2)
        {"id": 4, "fecha": date(2026, 12, 9), "franja_id": 11},  # miércoles hábil (3/2 -> sobre)
    ]
    res = dominio.recalcular_estados_mes(comidas, conv, festivos=set())
    assert res == [
        (1, "dentro", 50),
        (2, "dentro", 50),
        (3, "dentro", 50),
        (4, "sobre_limite", 50),
    ]


def test_s02_fecha_especial_solo_autoriza_su_franja():
    """S-02: fecha especial de almuerzo no autoriza cena/desayuno ese mismo sábado."""
    sabado = date(2026, 12, 5)
    conv = _convenio_vigente(cupos={10: 10, 11: 10}, fechas_especiales=[(sabado, 11)])
    assert dominio.evaluar_estado_convenio(
        sabado, 11, conv, es_habil=False, usadas_habiles_mes=0
    ) == ("dentro", 50)
    assert dominio.evaluar_estado_convenio(
        sabado, 10, conv, es_habil=False, usadas_habiles_mes=0
    ) == ("fuera_de_fecha", 50)


def test_s07_festivo_entre_semana_no_es_habil_ni_consume_cupo():
    """S-07: martes 8 dic 2026 festivo en Colombia → no es día hábil."""
    martes_festivo = date(2026, 12, 8)
    festivos = {martes_festivo}
    assert dominio.es_dia_habil(martes_festivo, festivos) is False
    assert dominio.es_dia_habil(date(2026, 12, 7), festivos) is True
    assert dominio.es_dia_habil(date(2026, 12, 6), festivos) is False  # domingo

    conv = _convenio_vigente(cupos={11: 1}, fechas_especiales=[])
    comidas = [
        {"id": 1, "fecha": martes_festivo, "franja_id": 11},  # festivo sin fecha especial
        {"id": 2, "fecha": date(2026, 12, 9), "franja_id": 11},  # miércoles hábil (1/1)
    ]
    res = dominio.recalcular_estados_mes(comidas, conv, festivos=festivos)
    assert res == [
        (1, "fuera_de_fecha", 50),
        (2, "dentro", 50),
    ]


# --- CL-06 · S-06, S-40: resolver_menu_comida -----------------------------------


def test_s06_menu_omitido_toma_tipo_del_convenio_normal_y_vegetariano():
    catalogo_alm = [MENU_ALMUERZO_NORMAL, MENU_ALMUERZO_VEG]

    assert dominio.resolver_menu_comida(
        None, FRANJA_ALMUERZO, _convenio_vigente(tipo_menu="normal"), catalogo_alm
    ) == (101, True)

    assert dominio.resolver_menu_comida(
        None, FRANJA_ALMUERZO, _convenio_vigente(tipo_menu="vegetariano"), catalogo_alm
    ) == (102, True)


def test_s06_convenio_vegetariano_en_franja_sin_variante_vegetariana_usa_normal():
    """En Desayuno o Refrigerio sin variante vegetariana, cae al menú normal de la franja."""
    assert dominio.resolver_menu_comida(
        None,
        FRANJA_DESAYUNO,
        _convenio_vigente(tipo_menu="vegetariano"),
        [MENU_DESAYUNO],
    ) == (100, True)


def test_cl06_menu_digitado_marca_menu_de_convenio_false_y_valida_categoria():
    catalogo_alm = [MENU_ALMUERZO_NORMAL, MENU_ALMUERZO_VEG]
    assert dominio.resolver_menu_comida(
        MENU_ALMUERZO_VEG,
        FRANJA_ALMUERZO,
        _convenio_vigente(tipo_menu="normal"),
        catalogo_alm,
    ) == (102, False)

    # Rechazar dieta de paciente o adicional (400)
    with pytest.raises(DatosInvalidos) as exc_dieta:
        dominio.resolver_menu_comida(
            DIETA_PACIENTE, FRANJA_ALMUERZO, _convenio_vigente(), catalogo_alm
        )
    assert "menu_dieta_id" in exc_dieta.value.campos

    with pytest.raises(DatosInvalidos) as exc_adic:
        dominio.resolver_menu_comida(
            ADICIONAL_GELATINA, FRANJA_ALMUERZO, _convenio_vigente(), catalogo_alm
        )
    assert "menu_dieta_id" in exc_adic.value.campos

    # Rechazar menú de otra franja (Desayuno en Almuerzo)
    with pytest.raises(DatosInvalidos) as exc_otra:
        dominio.resolver_menu_comida(
            MENU_DESAYUNO, FRANJA_ALMUERZO, _convenio_vigente(), catalogo_alm
        )
    assert "menu_dieta_id" in exc_otra.value.campos


def test_s40_sin_convenio_exige_menu_explicito():
    """S-40 (D1): sin convenio vigente, omitir `menu_dieta_id` falla con 400; enviarlo pasa."""
    catalogo_alm = [MENU_ALMUERZO_NORMAL, MENU_ALMUERZO_VEG]

    with pytest.raises(DatosInvalidos) as exc_sin_conv:
        dominio.resolver_menu_comida(None, FRANJA_ALMUERZO, None, catalogo_alm)
    assert "menu_dieta_id" in exc_sin_conv.value.campos

    with pytest.raises(DatosInvalidos) as exc_term:
        dominio.resolver_menu_comida(
            None, FRANJA_ALMUERZO, _convenio_vigente(estado="terminado"), catalogo_alm
        )
    assert "menu_dieta_id" in exc_term.value.campos

    assert dominio.resolver_menu_comida(
        MENU_ALMUERZO_NORMAL, FRANJA_ALMUERZO, None, catalogo_alm
    ) == (101, False)


# --- CL-07 · S-08, CL-04, S-41: franjas de médicos y marcaciones ----------------


def test_s08_refrigerio_medicos_valido_y_franjas_pacientes_o_intermedias_rechazadas():
    """S-08 + CL-07: Refrigerio de médicos (20:00-21:00) se acepta; pacientes/intermedia → 400."""
    assert dominio.es_franja_de_medicos(FRANJA_REFRIGERIO) is True
    assert dominio.resolver_menu_comida(
        None, FRANJA_REFRIGERIO, _convenio_vigente(), [MENU_REFRIGERIO]
    ) == (103, True)

    with pytest.raises(DatosInvalidos) as exc_pac:
        dominio.exigir_franja_de_medicos(FRANJA_PACIENTES)
    assert "franja_id" in exc_pac.value.campos

    with pytest.raises(DatosInvalidos) as exc_int:
        dominio.exigir_franja_de_medicos(FRANJA_INTERMEDIA)
    assert "franja_id" in exc_int.value.campos


def test_s08_franja_de_marcacion_asigna_todas_las_franjas_medicos_incluido_refrigerio():
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 6, 0), FRANJAS_MEDICOS) == 10
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 8, 30), FRANJAS_MEDICOS) == 10
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 12, 15), FRANJAS_MEDICOS) == 11
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 18, 0), FRANJAS_MEDICOS) == 12
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 20, 30), FRANJAS_MEDICOS) == 13
    # 15:10 cae en Onces de pacientes (no de médicos) → debe devolver None
    assert dominio.franja_de_marcacion(datetime(2026, 12, 7, 15, 10), FRANJAS_MEDICOS) is None


def test_s41_marcacion_fuera_de_horario_devuelve_none_y_soporta_tolerancia_configurable():
    """CL-04 + S-41: con tolerancia 0 (defecto), 11:50 → None; con tolerancia 15 → Almuerzo."""
    instante = time(11, 50)
    assert dominio.TOLERANCIA_MARCACION_MIN == 0
    assert dominio.franja_de_marcacion(instante, FRANJAS_MEDICOS) is None
    assert dominio.franja_de_marcacion(instante, FRANJAS_MEDICOS, tolerancia_min=15) == 11
    # 08:30:01 excede el fin exacto de Desayuno (08:30:00)
    assert dominio.franja_de_marcacion(time(8, 30, 1), FRANJAS_MEDICOS) is None


# --- CL-05: recálculo determinista del mes --------------------------------------


def test_cl05_recalcular_estados_mes_orden_determinista_y_bajada_de_cupo():
    """CL-05: aunque lleguen desordenadas, ordena por (fecha ASC, id ASC) y es idempotente."""
    conv_bajo = _convenio_vigente(cupos={11: 2})
    comidas_desordenadas = [
        {"id": 30, "fecha": date(2026, 12, 3), "franja_id": 11},
        {"id": 10, "fecha": date(2026, 12, 1), "franja_id": 11},
        {"id": 20, "fecha": date(2026, 12, 2), "franja_id": 11},
        {"id": 40, "fecha": date(2026, 12, 4), "franja_id": 11},
    ]
    esperado = [
        (10, "dentro", 50),
        (20, "dentro", 50),
        (30, "sobre_limite", 50),
        (40, "sobre_limite", 50),
    ]
    assert dominio.recalcular_estados_mes(comidas_desordenadas, conv_bajo, set()) == esperado
    # Idempotente al repetir
    assert dominio.recalcular_estados_mes(comidas_desordenadas, conv_bajo, set()) == esperado


def test_cl05_recalcular_estados_mes_cuando_convenio_se_termina():
    comidas = [
        {"id": 1, "fecha": date(2026, 12, 1), "franja_id": 11},
        {"id": 2, "fecha": date(2026, 12, 2), "franja_id": 11},
    ]
    res = dominio.recalcular_estados_mes(comidas, _convenio_vigente(estado="terminado"), set())
    assert res == [(1, "sin_convenio", None), (2, "sin_convenio", None)]


# --- Endurecimiento T0/T1: casos límite adicionales -----------------------------


def test_evaluar_estado_convenio_mes_distinto_lanza_value_error():
    conv_nov = _convenio_vigente()
    conv_nov["mes"] = date(2026, 11, 1)
    with pytest.raises(ValueError, match="no corresponde"):
        dominio.evaluar_estado_convenio(
            date(2026, 12, 7), 11, conv_nov, es_habil=True, usadas_habiles_mes=0
        )


def test_s01_fechas_especiales_no_se_suman_al_cupo(monkeypatch):
    """Con `FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO=False`, las fechas especiales consumen del
    mismo cupo mensual y solo incrementan `usadas` cuando quedan `dentro` (nunca en
    `fuera_de_fecha`)."""
    monkeypatch.setattr(dominio, "FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO", False)
    sabado_sin_esp = date(2026, 12, 5)
    domingo_esp = date(2026, 12, 6)
    conv = _convenio_vigente(cupos={11: 2}, fechas_especiales=[(domingo_esp, 11)])
    comidas = [
        {"id": 1, "fecha": date(2026, 12, 1), "franja_id": 11},  # hábil (1/2) -> dentro
        {"id": 2, "fecha": sabado_sin_esp, "franja_id": 11},  # fuera_de_fecha (no consume)
        {"id": 3, "fecha": domingo_esp, "franja_id": 11},  # especial (2/2) -> dentro
        {"id": 4, "fecha": date(2026, 12, 7), "franja_id": 11},  # hábil (3/2) -> sobre_limite
    ]
    res = dominio.recalcular_estados_mes(comidas, conv, festivos=set())
    assert res == [
        (1, "dentro", 50),
        (2, "fuera_de_fecha", 50),
        (3, "dentro", 50),
        (4, "sobre_limite", 50),
    ]

    # También en evaluación directa cuando el cupo ya está agotado → sobre_limite
    assert dominio.evaluar_estado_convenio(
        domingo_esp, 11, conv, es_habil=False, usadas_habiles_mes=2
    ) == ("sobre_limite", 50)


def test_s07_festivo_con_fecha_especial_queda_dentro():
    martes_festivo = date(2026, 12, 8)
    conv = _convenio_vigente(cupos={11: 1}, fechas_especiales=[(martes_festivo, 11)])
    assert dominio.evaluar_estado_convenio(
        martes_festivo, 11, conv, es_habil=False, usadas_habiles_mes=1
    ) == ("dentro", 50)


def test_s40_exigir_menu_sin_convenio_false_asigna_normal_o_falla_si_ambiguo(monkeypatch):
    monkeypatch.setattr(dominio, "EXIGIR_MENU_SIN_CONVENIO", False)
    catalogo = [MENU_ALMUERZO_NORMAL, MENU_ALMUERZO_VEG]
    assert dominio.resolver_menu_comida(None, FRANJA_ALMUERZO, None, catalogo) == (101, False)

    # Catálogo con 2 menús normales (ambiguo) → DatosInvalidos
    otro_normal = {"id": 109, "categoria": "menu_medico", "nombre": "Almuerzo especial médicos"}
    with pytest.raises(DatosInvalidos) as exc_amb:
        dominio.resolver_menu_comida(
            None, FRANJA_ALMUERZO, None, [MENU_ALMUERZO_NORMAL, otro_normal]
        )
    assert "menu_dieta_id" in exc_amb.value.campos

    # Catálogo vacío → DatosInvalidos
    with pytest.raises(DatosInvalidos) as exc_vacio:
        dominio.resolver_menu_comida(None, FRANJA_ALMUERZO, None, [])
    assert "menu_dieta_id" in exc_vacio.value.campos


def test_cl06_cl07_rechaza_franja_inactiva_menu_inactivo_sin_servicio_y_catalogo_ambiguo():
    franja_inactiva = {**FRANJA_ALMUERZO, "activa": False}
    assert dominio.es_franja_de_medicos(franja_inactiva) is False
    with pytest.raises(DatosInvalidos):
        dominio.resolver_menu_comida(
            None, franja_inactiva, _convenio_vigente(), [MENU_ALMUERZO_NORMAL]
        )

    menu_inactivo = {**MENU_ALMUERZO_NORMAL, "activo": False}
    with pytest.raises(DatosInvalidos) as exc_inact:
        dominio.resolver_menu_comida(
            menu_inactivo, FRANJA_ALMUERZO, _convenio_vigente(), [menu_inactivo]
        )
    assert "menu_dieta_id" in exc_inact.value.campos

    menu_sin_srv = {**MENU_ALMUERZO_NORMAL, "sin_servicio": True}
    with pytest.raises(DatosInvalidos) as exc_srv:
        dominio.resolver_menu_comida(
            menu_sin_srv, FRANJA_ALMUERZO, _convenio_vigente(), [menu_sin_srv]
        )
    assert "menu_dieta_id" in exc_srv.value.campos

    # Catálogo vacío con convenio vigente → DatosInvalidos
    with pytest.raises(DatosInvalidos):
        dominio.resolver_menu_comida(None, FRANJA_ALMUERZO, _convenio_vigente(), [])

    # Catálogo ambiguo (2 normales) con convenio vigente → DatosInvalidos
    otro_normal = {"id": 109, "categoria": "menu_medico", "nombre": "Almuerzo ejecutivo médicos"}
    with pytest.raises(DatosInvalidos):
        dominio.resolver_menu_comida(
            None, FRANJA_ALMUERZO, _convenio_vigente(), [MENU_ALMUERZO_NORMAL, otro_normal]
        )


def test_s41_franja_de_marcacion_datetime_aware_utc_y_desempate_con_tolerancia():
    # 17:30 UTC == 12:30 America/Bogota → Almuerzo (12:00–14:30)
    dt_utc = datetime(2026, 12, 7, 17, 30, 0, tzinfo=UTC)
    assert dominio.franja_de_marcacion(dt_utc, FRANJAS_MEDICOS) == 11

    # 01:30 UTC del día siguiente == 20:30 America/Bogota → Refrigerio (20:00–21:00)
    dt_utc_ref = datetime(2026, 12, 8, 1, 30, 0, tzinfo=UTC)
    assert dominio.franja_de_marcacion(dt_utc_ref, FRANJAS_MEDICOS) == 13

    # Desempate con tolerancia_min > 0:
    # Comida termina 19:30 (orden 3, id 12), Refrigerio inicia 20:00 (orden 4, id 13).
    # 19:45 está a 15 min exactos de ambos bordes → desempate determinista por orden/id (Comida=12).
    assert dominio.franja_de_marcacion(time(19, 45), FRANJAS_MEDICOS, tolerancia_min=15) == 12
    # 19:50 está a 10 min de Refrigerio y 20 min de Comida → gana el más cercano (Refrigerio=13).
    assert dominio.franja_de_marcacion(time(19, 50), FRANJAS_MEDICOS, tolerancia_min=25) == 13


def test_cl05_recalcular_multiples_franjas_y_usadas_iniciales_de_periodo_aprobado():
    conv = _convenio_vigente(cupos={10: 1, 11: 3})
    comidas = [
        {"id": 1, "fecha": date(2026, 12, 16), "franja_id": 10},  # Desayuno 1/1 -> dentro
        {"id": 2, "fecha": date(2026, 12, 17), "franja_id": 10},  # Desayuno 2/1 -> sobre_limite
        {"id": 3, "fecha": date(2026, 12, 16), "franja_id": 11},  # Almuerzo (2+1)/3 -> dentro
        {"id": 4, "fecha": date(2026, 12, 17), "franja_id": 11},  # Almuerzo (2+2)/3 -> sobre_limite
    ]
    # Simula 2 almuerzos ya consumidos en la 1ra quincena (periodo aprobado)
    res = dominio.recalcular_estados_mes(comidas, conv, festivos=set(), usadas_iniciales={11: 2})
    assert res == [
        (1, "dentro", 50),
        (3, "dentro", 50),
        (2, "sobre_limite", 50),
        (4, "sobre_limite", 50),
    ]
