"""Pruebas unitarias puras de `liquidacion.dominio` (sin BD ni HTTP) [guía P10 T1].

Cubren el cálculo financiero (RNF-08, CL-01), los ajustes de solo valor (S-26, CL-03), el
impuesto solo en menús de médicos (S-23), qué se liquida (CL-04, CL-06, CL-07, S-33), las
claves de origen (CL-02, S-30) y la validación de rango y agrupación (CL-09).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from sgda.core.errores import Codigos, RangoInvalido
from sgda.modulos.liquidacion import dominio
from sgda.modulos.liquidacion.dominio import FiltroNoPermitido

D = Decimal

# --- calcular_linea ------------------------------------------------------------------


def test_linea_conserva_cinco_decimales_sin_redondear_a_pesos():
    valor, impuesto = dominio.calcular_linea(3, D("11899.44333"), D("0"))
    assert valor == D("35698.32999")
    assert impuesto == D("0.00000")


def test_s23_impuesto_del_ocho_por_ciento_solo_cuando_se_pasa_el_porcentaje():
    # Menú de médico (8 %) frente a dieta de paciente (0 %): la misma cantidad y precio.
    valor_m, impuesto_m = dominio.calcular_linea(10, D("9500.00000"), D("8.00"))
    valor_d, impuesto_d = dominio.calcular_linea(10, D("9500.00000"), D("0.00"))
    assert (valor_m, impuesto_m) == (D("95000.00000"), D("7600.00000"))
    assert (valor_d, impuesto_d) == (D("95000.00000"), D("0.00000"))


def test_impuesto_se_ajusta_a_cinco_decimales_half_up():
    # 1 × 11899.44333 × 8 % = 951.9554664 -> 951.95547 (5 decimales, no pesos).
    valor, impuesto = dominio.calcular_linea(1, D("11899.44333"), D("8.00"))
    assert valor == D("11899.44333")
    assert impuesto == D("951.95547")


def test_linea_con_cantidad_cero_es_cero():
    assert dominio.calcular_linea(0, D("19716.45000"), D("8")) == (D("0E-5"), D("0E-5"))


@pytest.mark.parametrize("valor", [1.5, True])
def test_linea_rechaza_float_y_bool(valor):
    with pytest.raises(TypeError):
        dominio.calcular_linea(1, valor, D("0"))
    with pytest.raises(TypeError):
        dominio.calcular_linea(1, D("1"), valor)


@pytest.mark.parametrize("cantidad", [1.0, "3", True])
def test_linea_exige_cantidad_entera(cantidad):
    with pytest.raises(TypeError):
        dominio.calcular_linea(cantidad, D("1"), D("0"))


def test_linea_rechaza_negativos():
    with pytest.raises(ValueError):
        dominio.calcular_linea(-1, D("1"), D("0"))
    with pytest.raises(ValueError):
        dominio.calcular_linea(1, D("-1"), D("0"))
    with pytest.raises(ValueError):
        dominio.calcular_linea(1, D("1"), D("-8"))


def test_linea_acepta_texto_para_el_precio():
    valor, _ = dominio.calcular_linea(2, "5778.58000", "0")
    assert valor == D("11557.16000")


# --- calcular_totales y CL-01 ----------------------------------------------------------


def test_cl01_redondeo_unico_al_final_con_cien_lineas():
    lineas = [dominio.calcular_linea(1, D("11899.44333"), D("8.00")) for _ in range(100)]
    totales = dominio.calcular_totales(lineas)
    assert totales.subtotal == D("1189944.33300")
    assert totales.impuestos == D("95195.54700")
    assert totales.registros == 100
    # (1189944.333 + 95195.547) = 1285139.880 -> 1285140 una sola vez.
    assert totales.total == D("1285140")


def test_cl01_redondear_por_linea_daria_otro_total():
    """Documenta por qué no se redondea por línea: 100 líneas de 0.5 cuestan 50 pesos
    exactos, pero redondeadas una a una (a 1 peso) darían 100."""
    lineas = [(D("0.50000"), D("0.00000")) for _ in range(100)]
    assert dominio.calcular_totales(lineas).total == D("50")
    por_linea = sum(dominio.redondear_a_pesos(v) for v, _ in lineas)
    assert por_linea == D("100")


def test_total_redondea_half_up_en_el_empate():
    assert dominio.calcular_totales([(D("10.50000"), D("0"))]).total == D("11")
    assert dominio.calcular_totales([(D("10.49999"), D("0"))]).total == D("10")


def test_totales_sin_lineas_es_cero():
    totales = dominio.calcular_totales([])
    assert (totales.subtotal, totales.impuestos, totales.valor_ajustes) == (0, 0, 0)
    assert totales.total == 0 and totales.registros == 0


def test_totales_nunca_son_float():
    totales = dominio.calcular_totales([(D("1.5"), D("0.1"))])
    for campo in (totales.subtotal, totales.impuestos, totales.valor_ajustes, totales.total):
        assert isinstance(campo, Decimal)


def test_totales_rechaza_float_en_las_lineas_y_en_los_ajustes():
    with pytest.raises(TypeError):
        dominio.calcular_totales([(1.5, D("0"))])
    with pytest.raises(TypeError):
        dominio.calcular_totales([], valor_ajustes=100.0)


def test_totales_desde_sumas_hace_el_mismo_redondeo_unico():
    lineas = [dominio.calcular_linea(1, D("11899.44333"), D("8.00")) for _ in range(100)]
    de_lineas = dominio.calcular_totales(lineas, D("500000"))
    de_sumas = dominio.totales_desde_sumas(D("1189944.33300"), D("95195.54700"), D("500000"), 100)
    assert de_sumas == de_lineas


def test_totales_desde_sumas_rechaza_float():
    with pytest.raises(TypeError):
        dominio.totales_desde_sumas(1.5, D("0"), D("0"), 1)


# --- Ajustes de solo valor (S-26, CL-03) -----------------------------------------------


def test_s26_ajustes_positivos_de_la_factura_de_octubre_suman_al_total():
    lineas = [dominio.calcular_linea(100, D("11899.44"), D("0"))]
    sin_ajuste = dominio.calcular_totales(lineas)
    con_ajuste = dominio.calcular_totales(lineas, D("500000") + D("1800000"))
    assert con_ajuste.valor_ajustes == D("2300000")
    assert con_ajuste.total - sin_ajuste.total == D("2300000")


def test_s26_ajuste_negativo_resta_y_el_total_puede_quedar_en_cero():
    totales = dominio.calcular_totales([(D("1000.00000"), D("0"))], D("-1000"))
    assert totales.valor_ajustes == D("-1000")
    assert totales.total == D("0")


def test_s26_ajustes_entran_al_redondeo_final_no_aparte():
    # 0.40 + 0.40 de ajuste = 0.80 -> 1 peso; redondeados por separado darían 0.
    totales = dominio.calcular_totales([(D("0.40000"), D("0"))], D("0.40000"))
    assert totales.total == D("1")


# --- Qué se liquida --------------------------------------------------------------------


def test_dieta_enviada_es_liquidable():
    assert dominio.decidir_liquidable_dieta("enviada") == (True, None)


def test_dieta_no_elaborada_nunca_se_liquida():
    assert dominio.decidir_liquidable_dieta("no_elaborada") == (False, "no_elaborada")
    # Aunque alguien resolviera «se paga», una no elaborada no cuenta.
    assert dominio.decidir_liquidable_dieta("no_elaborada", "resuelta_se_paga") == (
        False,
        "no_elaborada",
    )


def test_cl04_no_entregada_pendiente_no_cuenta_hasta_resolverse():
    assert dominio.decidir_liquidable_dieta("no_entregada") == (False, "no_entregada_pendiente")


def test_cl04_no_entregada_resuelta_se_paga_si_cuenta():
    assert dominio.decidir_liquidable_dieta("no_entregada", "resuelta_se_paga") == (True, None)


def test_cl04_no_entregada_resuelta_no_se_paga_no_cuenta():
    assert dominio.decidir_liquidable_dieta("no_entregada", "resuelta_no_se_paga") == (
        False,
        "no_entregada",
    )


@pytest.mark.parametrize("estado", ["programada", "cancelada", "reemplazada"])
def test_dieta_sin_enviar_no_es_liquidable(estado):
    assert dominio.decidir_liquidable_dieta(estado) == (False, "no_enviada")


def test_cl06_comida_dentro_con_marcacion_es_liquidable():
    assert dominio.decidir_liquidable_comida("dentro", 7) == (True, None)


def test_cl06_comida_dentro_sin_marcacion_no_es_liquidable():
    assert dominio.decidir_liquidable_comida("dentro", None) == (False, "sin_marcacion")


@pytest.mark.parametrize("estado", ["sin_convenio", "sobre_limite", "fuera_de_fecha"])
def test_cl06_comida_fuera_del_convenio_se_guarda_con_su_motivo(estado):
    assert dominio.decidir_liquidable_comida(estado, 7) == (False, estado)
    assert dominio.decidir_liquidable_comida(estado, None) == (False, estado)


def test_comida_con_estado_desconocido_es_error_de_programacion():
    with pytest.raises(ValueError):
        dominio.decidir_liquidable_comida("otro", 1)


def test_cl07_nada_via_oral_no_genera_servicio_de_dieta():
    assert dominio.genera_servicio_de_dieta(sin_servicio=True) is False
    assert dominio.genera_servicio_de_dieta(sin_servicio=False) is True


# --- Claves de origen (CL-02, S-30) ------------------------------------------------------


def test_claves_de_origen():
    assert dominio.clave_dieta(15) == "dieta:15"
    assert dominio.clave_observacion(3) == "obs:3"
    assert dominio.clave_peticion(9) == "pet:9"
    assert dominio.clave_comida(21) == "comida:21"
    assert dominio.clave_ajuste(4) == "ajuste:4"
    assert dominio.clave_origen("dieta", 15) == dominio.clave_dieta(15)


def test_s30_dos_registros_del_mismo_paciente_tienen_claves_distintas():
    assert dominio.clave_dieta(100) != dominio.clave_dieta(101)


def test_clave_de_origen_con_tipo_desconocido_falla():
    with pytest.raises(ValueError):
        dominio.clave_origen("otro", 1)


def test_las_claves_caben_en_la_columna():
    # `clave_origen` es VARCHAR(60).
    assert len(dominio.clave_dieta(2**63 - 1)) <= 60


# --- Rango y agrupación (CL-09) ----------------------------------------------------------


def test_agrupacion_acepta_cero_una_y_dos_dimensiones():
    desde, hasta = date(2026, 11, 1), date(2026, 11, 30)
    assert dominio.validar_rango_y_agrupacion(desde, hasta, None) == ()
    assert dominio.validar_rango_y_agrupacion(desde, hasta, "") == ()
    assert dominio.validar_rango_y_agrupacion(desde, hasta, "fecha") == ("fecha",)
    assert dominio.validar_rango_y_agrupacion(desde, hasta, "concepto,franja") == (
        "concepto",
        "franja",
    )
    assert dominio.validar_rango_y_agrupacion(desde, hasta, ["area", "servicio"]) == (
        "area",
        "servicio",
    )


def test_agrupacion_tolera_espacios_y_comas_sobrantes():
    assert dominio.parsear_agrupacion(" concepto , franja ,") == ("concepto", "franja")


def test_las_diez_dimensiones_son_validas_de_a_una():
    assert len(dominio.DIMENSIONES_CONSULTA) == 10
    for dimension in dominio.DIMENSIONES_CONSULTA:
        assert dominio.validar_agrupacion(dimension) == (dimension,)


def test_el_resumen_guardado_no_incluye_fecha():
    assert len(dominio.DIMENSIONES_RESUMEN) == 9
    assert "fecha" not in dominio.DIMENSIONES_RESUMEN


@pytest.mark.parametrize(
    "agrupar_por",
    ["concepto,franja,area", "concepto,concepto", "paciente", "concepto,paciente", "id; drop"],
)
def test_cl09_agrupacion_invalida_es_filtro_no_permitido(agrupar_por):
    with pytest.raises(FiltroNoPermitido) as error:
        dominio.validar_agrupacion(agrupar_por)
    assert error.value.http == 400
    assert error.value.codigo == Codigos.FILTRO_NO_PERMITIDO
    assert "agrupar_por" in error.value.campos


def test_cl09_rango_de_366_dias_es_valido_y_367_no():
    # Se cuentan «desde» y «hasta»: del 1 de enero de 2026 al 1 de enero de 2027 son 366 días.
    desde = date(2026, 1, 1)
    assert dominio.validar_rango(desde, date(2027, 1, 1)) == 366
    with pytest.raises(RangoInvalido) as error:
        dominio.validar_rango(desde, date(2027, 1, 2))
    assert error.value.http == 400
    assert error.value.codigo == Codigos.RANGO_INVALIDO


def test_cl09_desde_posterior_a_hasta_es_rango_invalido():
    with pytest.raises(RangoInvalido):
        dominio.validar_rango(date(2026, 11, 2), date(2026, 11, 1))


def test_cl09_un_solo_dia_es_valido():
    assert dominio.validar_rango(date(2026, 11, 1), date(2026, 11, 1)) == 1


def test_el_rango_se_valida_antes_que_la_agrupacion():
    with pytest.raises(RangoInvalido):
        dominio.validar_rango_y_agrupacion(date(2026, 1, 1), date(2028, 1, 1), "paciente")
