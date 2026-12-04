"""Pruebas de las reglas puras de `parametros` (sin base de datos) [guía P2 T1]."""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal

import pytest

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.modulos.parametros import dominio

# --- No traslape de rangos de fechas --------------------------------------------


def test_rangos_abiertos_se_traslapan():
    # Dos vigencias abiertas (hasta=None) siempre chocan.
    assert dominio.rangos_se_traslapan(date(2026, 1, 1), None, date(2027, 1, 1), None)


def test_rangos_contiguos_por_dia_se_traslapan():
    # Extremos inclusivos: compartir un día es traslape (fechas de servicio).
    assert dominio.rangos_se_traslapan(
        date(2026, 1, 1), date(2026, 6, 30), date(2026, 6, 30), date(2026, 12, 31)
    )


def test_rangos_separados_no_se_traslapan():
    assert not dominio.rangos_se_traslapan(
        date(2026, 1, 1), date(2026, 6, 30), date(2026, 7, 1), date(2026, 12, 31)
    )


def test_exigir_sin_traslape_lanza_conflicto():
    with pytest.raises(Conflicto) as e:
        dominio.exigir_sin_traslape(date(2026, 1, 1), None, date(2026, 5, 1), None, mensaje="Choca")
    assert e.value.codigo == Codigos.YA_EXISTE


def test_rango_valido_rechaza_hasta_anterior():
    with pytest.raises(DatosInvalidos):
        dominio.rango_valido(date(2026, 6, 1), date(2026, 1, 1))


# --- Horarios de franjas --------------------------------------------------------


def test_horarios_contiguos_no_se_traslapan():
    # Desayuno 07:00-08:30 y Nueves 10:00-10:30 no chocan; contiguos tampoco.
    assert not dominio.horarios_se_traslapan(time(8, 30), time(10, 0), time(10, 0), time(10, 30))


def test_horarios_superpuestos_se_traslapan():
    assert dominio.horarios_se_traslapan(time(7, 0), time(9, 0), time(8, 30), time(10, 0))


def test_horario_invalido_desde_despues_de_hasta():
    with pytest.raises(DatosInvalidos):
        dominio.exigir_horario_valido(time(9, 0), time(8, 0))


# --- Incremento de precios (D2: 5 decimales, ROUND_HALF_UP) ---------------------


def test_incremento_redondea_a_cinco_decimales():
    # 19716.45390 * 1.051 = 20721.992... -> 5 decimales
    nuevo = dominio.aplicar_incremento(Decimal("19716.45390"), Decimal("5.1"))
    assert nuevo == Decimal("20721.99305")
    assert isinstance(nuevo, Decimal)


def test_incremento_cero_conserva_valor():
    assert dominio.aplicar_incremento(Decimal("18400.00000"), Decimal("0")) == Decimal(
        "18400.00000"
    )


# --- Periodo aprobado (inmutabilidad) -------------------------------------------


def test_periodo_aprobado_bloquea():
    with pytest.raises(Conflicto) as e:
        dominio.exigir_fecha_no_en_periodo_aprobado(dominio.ESTADO_APROBADO, "Noviembre 2026")
    assert e.value.codigo == Codigos.PERIODO_APROBADO


@pytest.mark.parametrize("estado", [None, "abierto", "cerrando", "en_revision"])
def test_periodo_no_aprobado_permite(estado):
    dominio.exigir_fecha_no_en_periodo_aprobado(estado, "Noviembre 2026")  # no lanza


# --- Franjas intermedias --------------------------------------------------------


def _franjas_pacientes_semilla() -> list[dominio.FranjaNormal]:
    # Las 6 franjas de pacientes del contrato 2026-2030 [API 6].
    return [
        dominio.FranjaNormal(1, "Desayuno", 1, time(7, 0), time(8, 30)),
        dominio.FranjaNormal(2, "Nueves", 2, time(10, 0), time(10, 30)),
        dominio.FranjaNormal(3, "Almuerzo", 3, time(12, 0), time(13, 30)),
        dominio.FranjaNormal(4, "Onces", 4, time(15, 0), time(15, 30)),
        dominio.FranjaNormal(5, "Comida", 5, time(17, 30), time(19, 0)),
        dominio.FranjaNormal(6, "Refrigerio", 6, time(19, 30), time(20, 0)),
    ]


def test_intermedias_madrugada_y_noche():
    inter = dominio.calcular_intermedias(_franjas_pacientes_semilla())
    primera = inter[0]
    assert primera.nombre == dominio.NOMBRE_MADRUGADA
    assert primera.desde == time(0, 0) and primera.hasta == time(7, 0)
    assert primera.anterior_id is None and primera.siguiente_id == 1

    ultima = inter[-1]
    assert ultima.nombre == dominio.NOMBRE_NOCHE
    assert ultima.desde == time(20, 0)
    assert ultima.anterior_id == 6 and ultima.siguiente_id is None


def test_intermedias_entre_consecutivas_con_vecinos():
    inter = dominio.calcular_intermedias(_franjas_pacientes_semilla())
    entre = next(i for i in inter if i.desde == time(8, 30))
    assert entre.nombre == "Entre desayuno y nueves"
    assert entre.hasta == time(10, 0)
    assert entre.anterior_id == 1 and entre.siguiente_id == 2


def test_intermedias_cubren_el_dia_sin_huecos():
    normales = sorted(_franjas_pacientes_semilla(), key=lambda f: f.orden)
    inter = dominio.calcular_intermedias(normales)
    # Uniendo normales + intermedias, el día queda cubierto de 00:00 a 23:59.
    tramos = [(f.desde, f.hasta) for f in normales] + [(i.desde, i.hasta) for i in inter]
    tramos.sort()
    assert tramos[0][0] == time(0, 0)
    assert tramos[-1][1] == time(23, 59)
    for (_, fin), (ini, _) in zip(tramos, tramos[1:], strict=False):
        assert fin == ini  # sin huecos ni solapes


def test_franjas_contiguas_no_generan_intermedia():
    # Dos franjas pegadas (08:00-12:00 y 12:00-14:00): no hay hueco entre ellas.
    normales = [
        dominio.FranjaNormal(1, "Mañana", 1, time(8, 0), time(12, 0)),
        dominio.FranjaNormal(2, "Tarde", 2, time(12, 0), time(14, 0)),
    ]
    inter = dominio.calcular_intermedias(normales)
    assert not any(i.desde == time(12, 0) and i.hasta == time(12, 0) for i in inter)
    # Sí hay Madrugada (00:00-08:00) y Noche (14:00-23:59).
    assert {i.nombre for i in inter} == {dominio.NOMBRE_MADRUGADA, dominio.NOMBRE_NOCHE}


def test_sin_franjas_una_intermedia_cubre_el_dia():
    inter = dominio.calcular_intermedias([])
    assert len(inter) == 1
    assert inter[0].desde == time(0, 0) and inter[0].hasta == time(23, 59)
