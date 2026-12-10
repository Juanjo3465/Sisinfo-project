"""Reglas puras de `envios` (sin base de datos) [guía P5 T1, §2B].

Franjas sintéticas en hora de Bogotá (UTC-5). Día de prueba: 8 dic 2026.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest

from sgda.core.errores import Codigos, ConfiguracionIncompleta, Conflicto, DatosInvalidos
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.envios import dominio as d

DIA = date(2026, 12, 8)
MANANA = date(2026, 12, 9)

DESAYUNO, ALMUERZO, ONCES, CENA, ENTRE_ALMUERZO_ONCES = 1, 2, 3, 4, 5


def _utc(fecha: date, hora: str) -> datetime:
    h, m = (int(x) for x in hora.split(":"))
    return datetime.combine(fecha, time(h, m), tzinfo=ZONA_LOCAL).astimezone(UTC)


def _franja(id_, nombre, tipo, dia, desde, hasta, siguiente_id=None):
    return d.FranjaEnvio(
        id=id_,
        nombre=nombre,
        tipo=tipo,
        inicio=_utc(dia, desde),
        fin=_utc(dia, hasta),
        siguiente_id=siguiente_id,
    )


DESAYUNO_F = _franja(DESAYUNO, "desayuno", d.FRANJA_NORMAL, DIA, "07:00", "09:00")
ALMUERZO_F = _franja(ALMUERZO, "almuerzo", d.FRANJA_NORMAL, DIA, "11:00", "13:00")
ONCES_F = _franja(ONCES, "onces", d.FRANJA_NORMAL, DIA, "15:00", "16:00")
CENA_F = _franja(CENA, "cena", d.FRANJA_NORMAL, DIA, "18:00", "20:00")
ENTRE_F = _franja(
    ENTRE_ALMUERZO_ONCES,
    "entre almuerzo y onces",
    d.FRANJA_INTERMEDIA,
    DIA,
    "13:00",
    "15:00",
    siguiente_id=ONCES,
)
NORMALES = [DESAYUNO_F, ALMUERZO_F, ONCES_F, CENA_F]
DESAYUNO_MANANA = _franja(DESAYUNO, "desayuno", d.FRANJA_NORMAL, MANANA, "07:00", "09:00")


# --- S-15 y CL-03: límite de envío tardío ---------------------------------------------


def test_cl03_intermedia_limita_al_inicio_de_su_normal_siguiente():
    limite = d.limite_envio(ENTRE_F, NORMALES, DESAYUNO_MANANA)
    assert limite.id == ONCES


def test_s15_normal_intermedia_del_dia_limita_al_inicio_de_la_normal_siguiente():
    assert d.limite_envio(DESAYUNO_F, NORMALES, DESAYUNO_MANANA).id == ALMUERZO
    assert d.limite_envio(ALMUERZO_F, NORMALES, DESAYUNO_MANANA).id == ONCES


def test_s15_ultima_normal_del_dia_limita_al_desayuno_del_dia_siguiente():
    limite = d.limite_envio(CENA_F, NORMALES, DESAYUNO_MANANA)
    assert limite is DESAYUNO_MANANA


def test_cl03_intermedia_sin_siguiente_cierra_el_dia_con_el_desayuno():
    sin_siguiente = _franja(
        ENTRE_ALMUERZO_ONCES, "entre", d.FRANJA_INTERMEDIA, DIA, "13:00", "15:00"
    )
    assert d.limite_envio(sin_siguiente, NORMALES, DESAYUNO_MANANA) is DESAYUNO_MANANA


def test_cl03_configuracion_incompleta_da_error_con_codigo_500():
    with pytest.raises(ConfiguracionIncompleta) as e:
        d.limite_envio(CENA_F, NORMALES, None)
    assert e.value.http == 500
    assert e.value.codigo == Codigos.CONFIGURACION_INCOMPLETA


# --- S-15: tardío y vencido ------------------------------------------------------------


def test_s15_envio_a_tiempo_no_es_tardio():
    limite = d.limite_envio(ALMUERZO_F, NORMALES, DESAYUNO_MANANA)
    assert d.evaluar_oportunidad_envio(_utc(DIA, "13:00"), ALMUERZO_F, limite) is False
    assert d.evaluar_oportunidad_envio(_utc(DIA, "12:59"), ALMUERZO_F, limite) is False


def test_s15_envio_despues_del_fin_y_antes_del_limite_es_tardio():
    limite = d.limite_envio(ALMUERZO_F, NORMALES, DESAYUNO_MANANA)
    assert d.evaluar_oportunidad_envio(_utc(DIA, "13:01"), ALMUERZO_F, limite) is True
    # Justo en el inicio de la siguiente franja sigue siendo tardío (ahora > fin, ahora <= límite).
    assert d.evaluar_oportunidad_envio(_utc(DIA, "15:00"), ALMUERZO_F, limite) is True


def test_s15_despues_del_limite_da_409_envio_vencido_con_hora_de_bogota():
    limite = d.limite_envio(ALMUERZO_F, NORMALES, DESAYUNO_MANANA)
    with pytest.raises(Conflicto) as e:
        d.evaluar_oportunidad_envio(_utc(DIA, "15:01"), ALMUERZO_F, limite)
    assert e.value.codigo == Codigos.ENVIO_VENCIDO
    assert e.value.http == 409
    assert "15:00" in str(e.value)


def test_s15_frontera_de_medianoche_en_bogota_para_la_ultima_franja_del_dia():
    limite = d.limite_envio(CENA_F, NORMALES, DESAYUNO_MANANA)
    # 23:59 y 00:30 del día siguiente, hora de Bogotá: todavía tardío.
    assert d.evaluar_oportunidad_envio(_utc(DIA, "23:59"), CENA_F, limite) is True
    assert d.evaluar_oportunidad_envio(_utc(MANANA, "00:30"), CENA_F, limite) is True
    # 07:00 (inicio del desayuno de mañana) aún es tardío; 07:01 ya venció.
    assert d.evaluar_oportunidad_envio(_utc(MANANA, "07:00"), CENA_F, limite) is True
    with pytest.raises(Conflicto) as e:
        d.evaluar_oportunidad_envio(_utc(MANANA, "07:01"), CENA_F, limite)
    assert e.value.codigo == Codigos.ENVIO_VENCIDO
    assert "07:00" in str(e.value)


def test_s15_el_fin_exacto_de_la_franja_no_es_tardio():
    limite = d.limite_envio(ALMUERZO_F, NORMALES, DESAYUNO_MANANA)
    assert d.evaluar_oportunidad_envio(ALMUERZO_F.fin, ALMUERZO_F, limite) is False


# --- CL-02: versión definitiva ---------------------------------------------------------


def test_cl02_version_definitiva_pasa():
    d.exigir_version_definitiva({"definitiva": True}, "almuerzo", _utc(DIA, "11:00"))


@pytest.mark.parametrize("version", [None, {"definitiva": False}, {"estado": "publicada"}])
def test_cl02_sin_version_definitiva_da_409_antes_del_corte_con_hora(version):
    with pytest.raises(Conflicto) as e:
        d.exigir_version_definitiva(version, "almuerzo", _utc(DIA, "11:00"))
    assert e.value.codigo == Codigos.ANTES_DEL_CORTE
    assert "11:00" in str(e.value)


def test_cl02_sin_corte_conocido_da_409_sin_hora():
    with pytest.raises(Conflicto) as e:
        d.exigir_version_definitiva(None, "almuerzo", None)
    assert e.value.codigo == Codigos.ANTES_DEL_CORTE


# --- CL-05: marcas de entrega ----------------------------------------------------------


@pytest.mark.parametrize("estado", ["programada", "registrada"])
def test_cl05_no_elaborada_solo_si_esta_pendiente(estado):
    d.validar_marca_entrega("no_elaborada", estado, "Se cayó la olla")


@pytest.mark.parametrize("estado", ["enviada", "no_entregada", "no_elaborada", "cancelada"])
def test_cl05_no_elaborada_sobre_no_pendiente_da_409(estado):
    with pytest.raises(Conflicto) as e:
        d.validar_marca_entrega("no_elaborada", estado, "motivo")
    assert e.value.codigo == Codigos.OPERACION_NO_PERMITIDA


def test_cl05_no_entregada_solo_si_fue_enviada():
    d.validar_marca_entrega("no_entregada", "enviada", "No llegó al piso")
    for estado in ("programada", "registrada", "no_entregada"):
        with pytest.raises(Conflicto) as e:
            d.validar_marca_entrega("no_entregada", estado, "motivo")
        assert e.value.codigo == Codigos.OPERACION_NO_PERMITIDA


@pytest.mark.parametrize("justificacion", [None, "", "   "])
def test_cl05_justificacion_obligatoria_da_400(justificacion):
    with pytest.raises(DatosInvalidos) as e:
        d.validar_marca_entrega("no_entregada", "enviada", justificacion)
    assert e.value.http == 400


def test_cl05_marca_desconocida_da_400():
    with pytest.raises(DatosInvalidos) as e:
        d.validar_marca_entrega("entregada", "enviada", "motivo")
    assert e.value.http == 400


def test_cl05_la_validacion_de_marca_va_antes_que_el_estado():
    # Un tipo de marca inválido responde 400 aunque el estado también lo haga inválido.
    with pytest.raises(DatosInvalidos):
        d.validar_marca_entrega("otra", "cancelada", "motivo")
    # Sin justificación responde 400 antes de mirar el estado.
    with pytest.raises(DatosInvalidos):
        d.validar_marca_entrega("no_entregada", "programada", "")
