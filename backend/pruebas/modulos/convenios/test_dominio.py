"""Pruebas unitarias de `convenios/dominio.py` (sin BD) [guía P6 T1]."""

from __future__ import annotations

from datetime import date

import pytest

from sgda.core.errores import DatosInvalidos
from sgda.modulos.convenios import dominio


def test_normalizar_mes_y_formatear():
    assert dominio.normalizar_mes("2026-06") == date(2026, 6, 1)
    assert dominio.normalizar_mes("2026-06-01") == date(2026, 6, 1)
    assert dominio.normalizar_mes(date(2026, 6, 15)) == date(2026, 6, 1)
    assert dominio.formatear_mes(date(2026, 6, 1)) == "2026-06"

    for invalido in ("", "2026-13", "2026-00", "2026-06-15", "junio 2026", "1999-01"):
        with pytest.raises(DatosInvalidos) as exc:
            dominio.normalizar_mes(invalido)
        assert "mes" in exc.value.campos


def test_normalizar_documento_preserva_ceros_como_texto():
    assert dominio.normalizar_documento("  0012345678  ") == "0012345678"
    with pytest.raises(DatosInvalidos):
        dominio.normalizar_documento("   ")
    with pytest.raises(DatosInvalidos):
        dominio.normalizar_documento("1" * 21)


def test_normalizar_nombre_y_servicio():
    assert dominio.normalizar_nombre_completo("  ana   maría  lópez ") == "ANA MARÍA LÓPEZ"
    assert dominio.normalizar_nombre_servicio("  Endocrinología   Clínica ") == (
        "Endocrinología Clínica"
    )
    assert dominio.clave_servicio_medico("ENDOCRINOLOGÍA") == "endocrinologia"
    assert dominio.clave_servicio_medico("  Endocrinologia  ") == "endocrinologia"


def test_es_dia_habil_considera_fines_de_semana_y_festivos():
    festivos = {date(2026, 6, 8), date(2026, 6, 15)}  # lunes festivos en Colombia
    assert dominio.es_dia_habil(date(2026, 6, 2), festivos) is True  # martes
    assert dominio.es_dia_habil(date(2026, 6, 6), festivos) is False  # sábado
    assert dominio.es_dia_habil(date(2026, 6, 7), festivos) is False  # domingo
    assert dominio.es_dia_habil(date(2026, 6, 8), festivos) is False  # festivo lunes


def test_s01_fechas_especiales_se_suman_al_cupo():
    assert dominio.FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO is True
    assert dominio.calcular_cupo_total_franja(21, 3) == 24


def test_s02_validar_fecha_especial_solo_fin_de_semana_o_festivo_del_mes():
    assert dominio.FRANJA_FECHA_ESPECIAL_POR_DEFECTO == "Almuerzo"
    festivos = {date(2026, 6, 8)}
    mes = date(2026, 6, 1)

    # Sábado, domingo y festivo del mes son válidos.
    dominio.validar_fecha_especial(date(2026, 6, 6), mes, festivos)
    dominio.validar_fecha_especial(date(2026, 6, 7), mes, festivos)
    dominio.validar_fecha_especial(date(2026, 6, 8), mes, festivos)

    # Día hábil del mes se rechaza.
    with pytest.raises(DatosInvalidos):
        dominio.validar_fecha_especial(date(2026, 6, 9), mes, festivos)

    # Fecha de otro mes se rechaza aunque sea sábado.
    with pytest.raises(DatosInvalidos):
        dominio.validar_fecha_especial(date(2026, 7, 4), mes, festivos)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Listado de Alimentación JUNIO 2026 (Actualizado 30052026).xlsx", date(2026, 6, 1)),
        ("Novedad 1 Alimentación Marzo 2026.xlsx", date(2026, 3, 1)),
        ("CONVENIOS_SETIEMBRE_2026", date(2026, 9, 1)),
        ("Listado de diciembre de 2027", date(2027, 12, 1)),
        ("convenios-2026-11.xlsx", date(2026, 11, 1)),
        ("convenios_06-2026.xlsx", date(2026, 6, 1)),
        ("03_2026_novedad.xlsx", date(2026, 3, 1)),
        ("Listado JUNIO 2026 actualizado 2026-05-30.xlsx", date(2026, 6, 1)),
        ("reporte_2026-05-30.xlsx", None),
        ("archivo_sin_fecha.xlsx", None),
        ("", None),
    ],
)
def test_s04_deducir_mes_desde_texto(texto, esperado):
    assert dominio.deducir_mes_desde_texto(texto) == esperado
