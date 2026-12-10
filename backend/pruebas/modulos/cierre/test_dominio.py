"""Pruebas unitarias del dominio de cierre (P9 T1): no tocan la base de datos."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from sgda.core.errores import Conflicto, DatosInvalidos
from sgda.modulos.cierre import dominio


def test_cada_tipo_tiene_destinos_momento_y_origen():
    for tipo in dominio.TIPOS:
        assert dominio.destinos_de(tipo), f"{tipo} sin destinos"
        assert tipo in dominio.MOMENTO_POR_TIPO
        assert tipo in dominio.ORIGEN_POR_TIPO


@pytest.mark.parametrize(
    ("tipo", "esperados"),
    [
        ("muchas_peticiones", {"nutricion", "enfermeria", "hoteleria"}),
        ("cambio_dieta_enviada", {"nutricion", "contratista", "hoteleria"}),
        ("no_elaborada", {"nutricion", "hoteleria"}),
        ("comida_sin_convenio", {"docencia", "hoteleria"}),
        ("diferencia_biometrico", {"hoteleria"}),
    ],
)
def test_destinos_por_tipo(tipo, esperados):
    assert set(dominio.destinos_de(tipo)) == esperados


def test_admin_ti_nunca_es_destino():
    for tipo in dominio.TIPOS:
        assert not dominio.rol_es_destino(tipo, "admin_ti")


def test_rol_es_destino():
    assert dominio.rol_es_destino("no_elaborada", "nutricion")
    assert not dominio.rol_es_destino("no_elaborada", "docencia")
    assert not dominio.rol_es_destino("diferencia_biometrico", "contratista")
    assert not dominio.rol_es_destino("no_elaborada", None)


@pytest.mark.parametrize(
    ("tipo", "resultado", "valido"),
    [
        ("no_elaborada", "informativa", True),
        ("no_elaborada", "se_paga", False),
        ("comida_sin_convenio", "informativa", True),
        ("comida_sobre_limite", "se_paga", False),
        ("cambio_dieta_enviada", "se_paga", True),
        ("cambio_dieta_enviada", "no_se_paga", True),
        ("cambio_dieta_enviada", "informativa", False),
        ("no_entregada", "se_paga", True),
        ("envio_sin_confirmar", "se_paga", True),
        ("envio_sin_confirmar", "informativa", False),
        ("diferencia_biometrico", "no_se_paga", True),
    ],
)
def test_matriz_resultado_valido(tipo, resultado, valido):
    if valido:
        dominio.exigir_resultado_valido(tipo, resultado)  # no lanza
    else:
        with pytest.raises(DatosInvalidos):
            dominio.exigir_resultado_valido(tipo, resultado)


def test_muchas_peticiones_no_se_resuelve_por_aqui():
    with pytest.raises(DatosInvalidos):
        dominio.exigir_resultado_valido("muchas_peticiones", "se_paga")


def test_exige_ajuste_solo_envio_y_biometrico_en_se_paga():
    assert dominio.exige_ajuste("envio_sin_confirmar", "se_paga")
    assert dominio.exige_ajuste("diferencia_biometrico", "se_paga")
    assert not dominio.exige_ajuste("envio_sin_confirmar", "no_se_paga")
    assert not dominio.exige_ajuste("no_entregada", "se_paga")


@pytest.mark.parametrize(
    ("resultado", "estado"),
    [
        ("se_paga", "resuelta_se_paga"),
        ("no_se_paga", "resuelta_no_se_paga"),
        ("informativa", "cerrada"),
    ],
)
def test_estado_tras_resolver(resultado, estado):
    assert dominio.estado_tras_resolver(resultado) == estado


def test_exigir_novedad_abierta_ok_y_conflicto():
    dominio.exigir_novedad_abierta("abierta", "La novedad", "M. Ortega", datetime(2026, 12, 1, 9))
    with pytest.raises(Conflicto) as exc:
        dominio.exigir_novedad_abierta(
            "resuelta_se_paga", "La novedad", "M. Ortega", datetime(2026, 12, 1, 9)
        )
    assert exc.value.codigo == "ya_enviado"


def test_validar_ajuste_valor():
    assert dominio.validar_ajuste_valor("dieta", Decimal("100.0")) == {}
    assert dominio.validar_ajuste_valor("dieta", Decimal("-50.0")) == {}
    assert "concepto" in dominio.validar_ajuste_valor("inexistente", Decimal("100"))
    assert "valor" in dominio.validar_ajuste_valor("dieta", Decimal("0"))
    assert "valor" in dominio.validar_ajuste_valor("dieta", None)


def test_clave_determinista_y_tardia():
    c1 = dominio.clave_novedad("diferencia_biometrico", date(2026, 12, 5), 10)
    c2 = dominio.clave_novedad("diferencia_biometrico", date(2026, 12, 5), 10)
    c3 = dominio.clave_novedad("diferencia_biometrico", date(2026, 12, 5), 11)
    assert c1 == c2
    assert c1 != c3
    assert c1.startswith("diferencia_biometrico:")
    tardia = dominio.clave_tardia(c1, 140)
    assert tardia == f"{c1}:tardia:140"
    assert tardia != c1


def test_periodo_vencido():
    assert dominio.periodo_vencido(date(2026, 11, 30), date(2026, 12, 1))
    assert not dominio.periodo_vencido(date(2026, 11, 30), date(2026, 11, 30))
    assert not dominio.periodo_vencido(date(2026, 11, 30), date(2026, 11, 29))
