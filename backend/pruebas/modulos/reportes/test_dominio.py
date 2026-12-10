"""Reglas puras de `reportes/dominio.py` [guía P11 T2]: CL-01, CL-04 (D3, S-16),
CL-05 y redondeo exacto en `Decimal`. Datos sintéticos."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from sgda.modulos.reportes import dominio
from sgda.modulos.reportes.puertos import (
    ConteoEntrega,
    EnvioReporte,
    LiquidacionPeriodo,
    PeticionReporte,
    ValorServido,
    VigenciaPresupuestal,
)

D = Decimal
DIA = date(2026, 11, 10)
T0 = datetime(2026, 11, 10, 12, 0)


def _peticion(
    id_: int = 1,
    *,
    tipo: str = "ahora",
    registrada: datetime = T0,
    hora_entrega: datetime | None = None,
    estado: str = "enviada",
    envio_id: int | None = 1,
    servicio_id: int = 4,
    menu_dieta_id: int = 7,
    cantidad: int = 1,
) -> PeticionReporte:
    return PeticionReporte(
        id=id_,
        fecha=DIA,
        franja_id=3,
        servicio_id=servicio_id,
        menu_dieta_id=menu_dieta_id,
        cantidad=cantidad,
        entrega_tipo=tipo,
        registrada_en=registrada,
        hora_entrega=hora_entrega if hora_entrega is not None else registrada,
        estado=estado,
        envio_id=envio_id,
        servicio_nombre=f"Piso sintético {servicio_id}",
        producto_nombre=f"Producto sintético {menu_dieta_id}",
    )


def _valor(
    fecha: date = DIA,
    total: str = "0",
    *,
    franja_id: int | None = 1,
    servicio_id: int | None = 4,
    area: str = "hospitalizacion",
    concepto: str = "dieta",
    cantidad: int = 1,
    subtotal: str | None = None,
    impuesto: str = "0",
) -> ValorServido:
    return ValorServido(
        fecha=fecha,
        franja_id=franja_id,
        servicio_id=servicio_id,
        area=area,
        concepto=concepto,
        cantidad=cantidad,
        subtotal=D(subtotal if subtotal is not None else total),
        impuesto=D(impuesto),
        total=D(total),
    )


# --- Aritmética: división por cero y redondeo exacto -------------------------------


def test_cl01_dividir_entre_cero_devuelve_none_sin_excepcion():
    assert dominio.dividir(D("10"), 0) is None
    assert dominio.dividir(D("0"), D("0")) is None  # 0/0 sería InvalidOperation
    assert dominio.porcentaje(0, 0) is None


def test_redondeo_mitad_hacia_arriba_en_dos_decimales():
    assert dominio.redondear_monto(D("0.125")) == D("0.13")  # banquero daría 0.12
    assert dominio.redondear_monto(D("2.675")) == D("2.68")  # float daría 2.67
    assert dominio.redondear_monto(D("-0.125")) == D("-0.13")
    assert dominio.porcentaje(2, 3) == D("66.67")
    assert dominio.porcentaje(1, 8) == D("12.50")
    assert dominio.porcentaje(1, 1) == D("100.00")


def test_suma_exacta_antes_de_redondear():
    # 3 × 0.005 = 0.015 → 0.02. Redondear cada parte (0.01 × 3 = 0.03) se pasaría.
    valores = [_valor(total="0.005") for _ in range(3)]
    assert dominio.proyeccion_mes(valores, DIA, DIA, DIA).total_a_la_fecha == D("0.02")


def test_dias_de_un_rango_de_una_sola_fecha():
    assert dominio.dias_del_rango(DIA, DIA) == 1
    assert dominio.dias_transcurridos(DIA, DIA, DIA) == 1
    assert dominio.dias_transcurridos(DIA, DIA, DIA - timedelta(days=1)) == 0
    assert dominio.dias_transcurridos(DIA, DIA + timedelta(days=9), DIA + timedelta(days=30)) == 10


# --- Oportunidad (D3, CL-04, S-16) --------------------------------------------------


def test_cl04_d3_ahora_mide_desde_registrada_en_con_borde_incluido():
    p = _peticion(tipo="ahora")
    assert dominio.enviada_a_tiempo(p, T0 + timedelta(minutes=30), 30) is True
    assert dominio.enviada_a_tiempo(p, T0 + timedelta(minutes=30, microseconds=1), 30) is False


def test_cl04_d3_franja_y_hora_miden_desde_hora_entrega():
    entrega = T0 + timedelta(hours=2)
    for tipo in ("franja", "hora"):
        p = _peticion(tipo=tipo, hora_entrega=entrega)
        # 2 h 20 min después de registrarla, pero 20 min después de la hora pedida.
        assert dominio.enviada_a_tiempo(p, entrega + timedelta(minutes=20), 30) is True
        assert dominio.enviada_a_tiempo(p, entrega + timedelta(minutes=31), 30) is False
        # Confirmar antes de la hora pedida también es a tiempo.
        assert dominio.enviada_a_tiempo(p, entrega - timedelta(minutes=15), 30) is True


def test_cl04_sin_confirmacion_no_esta_a_tiempo():
    assert dominio.enviada_a_tiempo(_peticion(), None, 30) is False


def test_s16_el_plazo_es_un_parametro_no_una_constante():
    p = _peticion()
    confirmada = T0 + timedelta(minutes=40)
    assert dominio.enviada_a_tiempo(p, confirmada, 30) is False
    assert dominio.enviada_a_tiempo(p, confirmada, 45) is True


def test_s44_cl04_indicador_excluye_canceladas_y_cuenta_sin_enviar_en_contra():
    peticiones = [
        _peticion(1, envio_id=10),  # a tiempo
        _peticion(2, envio_id=11),  # tarde
        _peticion(3, envio_id=None, estado="no_elaborada"),  # sin enviar
        _peticion(4, envio_id=None, estado="cancelada"),  # no cuenta
    ]
    confirmaciones = {10: T0 + timedelta(minutes=5), 11: T0 + timedelta(minutes=90)}
    resultado = dominio.oportunidad_peticiones(peticiones, confirmaciones, 30)
    assert (resultado.registradas, resultado.enviadas) == (3, 2)
    assert (resultado.a_tiempo, resultado.fuera_de_plazo, resultado.sin_enviar) == (1, 1, 1)
    assert resultado.porcentaje == D("33.33")


def test_cl01_oportunidad_sin_peticiones_da_porcentaje_none():
    resultado = dominio.oportunidad_peticiones([], {}, 30)
    assert resultado.registradas == 0
    assert resultado.porcentaje is None
    solo_canceladas = [_peticion(estado="cancelada")]
    assert dominio.oportunidad_peticiones(solo_canceladas, {1: T0}, 30).porcentaje is None


def test_peticiones_por_servicio_y_producto_suma_cantidades_sin_canceladas():
    filas = dominio.peticiones_por_servicio_y_producto(
        [
            _peticion(1, servicio_id=5, menu_dieta_id=2, cantidad=2),
            _peticion(2, servicio_id=4, menu_dieta_id=9, cantidad=1),
            _peticion(3, servicio_id=5, menu_dieta_id=2, cantidad=3),
            _peticion(4, servicio_id=5, menu_dieta_id=2, cantidad=8, estado="cancelada"),
        ]
    )
    assert filas == [
        {
            "servicio_id": 4,
            "servicio": "Piso sintético 4",
            "menu_dieta_id": 9,
            "producto": "Producto sintético 9",
            "cantidad": 1,
        },
        {
            "servicio_id": 5,
            "servicio": "Piso sintético 5",
            "menu_dieta_id": 2,
            "producto": "Producto sintético 2",
            "cantidad": 5,
        },
    ]


# --- Envíos ---------------------------------------------------------------------------


def _envio(id_, confirmado: datetime | None, *, limite: datetime | None = T0, servicio=4):
    return EnvioReporte(id_, DIA, 1, servicio, limite, confirmado)


def test_cumplimiento_envios_por_servicio_y_franja_con_tardanza_promedio():
    filas = dominio.cumplimiento_envios(
        [
            _envio(1, T0),  # justo en el límite: a tiempo
            _envio(2, T0 + timedelta(minutes=10)),
            _envio(3, T0 + timedelta(minutes=5, seconds=20)),
            _envio(4, None),
        ]
    )
    assert len(filas) == 1
    fila = filas[0]
    assert (fila["total"], fila["a_tiempo"], fila["tarde"], fila["sin_confirmar"]) == (4, 1, 2, 1)
    assert fila["porcentaje_cumplimiento"] == D("25.00")
    # (10 + 5.333…) / 2 = 7.666… → 7.67
    assert fila["tardanza_promedio_min"] == D("7.67")


def test_cl01_envios_sin_tardanzas_dan_promedio_none():
    fila = dominio.cumplimiento_envios([_envio(1, T0 - timedelta(minutes=3))])[0]
    assert fila["porcentaje_cumplimiento"] == D("100.00")
    assert fila["tardanza_promedio_min"] is None
    assert dominio.cumplimiento_envios([]) == []


def test_entregas_fallidas_siempre_trae_las_dos_claves():
    assert dominio.entregas_fallidas_por_tipo([]) == {"no_elaborada": 0, "no_entregada": 0}
    conteos = [
        ConteoEntrega(DIA, 1, 4, "no_entregada", 2),
        ConteoEntrega(DIA, 2, 4, "no_entregada", 1),
    ]
    assert dominio.entregas_fallidas_por_tipo(conteos)["no_entregada"] == 3


# --- Consumo --------------------------------------------------------------------------


def test_cl01_racion_dia_sin_censo_o_con_cero_camas_da_none():
    otro = DIA + timedelta(days=1)
    tercero = DIA + timedelta(days=2)
    valores = [_valor(DIA, "100.00"), _valor(otro, "50.00"), _valor(tercero, "30.00")]
    filas = dominio.costo_racion_paciente_dia(valores, {DIA: 3, otro: 0}, DIA, tercero)
    assert filas[0]["costo"] == D("33.33")
    assert (filas[1]["camas_ocupadas"], filas[1]["costo"]) == (0, None)
    assert (filas[2]["camas_ocupadas"], filas[2]["costo"]) == (0, None)  # sin censo


def test_s45_racion_cuenta_solo_conceptos_de_paciente_y_lista_todos_los_dias():
    valores = [
        _valor(DIA, "90.00"),
        _valor(DIA, "10.00", concepto="adicional"),
        _valor(DIA, "500.00", concepto="residente"),
    ]
    filas = dominio.costo_racion_paciente_dia(valores, {DIA: 4}, DIA, DIA + timedelta(days=1))
    assert filas[0]["valor"] == D("100.00") and filas[0]["costo"] == D("25.00")
    assert filas[1] == {
        "fecha": DIA + timedelta(days=1),
        "valor": D("0.00"),
        "camas_ocupadas": 0,
        "costo": None,
    }


def test_cl01_proyeccion_sin_dias_transcurridos_es_cero():
    futuro = DIA + timedelta(days=5)
    resultado = dominio.proyeccion_mes([], futuro, futuro + timedelta(days=29), DIA)
    assert resultado.dias_transcurridos == 0
    assert resultado.promedio_por_dia == D("0.00")
    assert resultado.proyeccion_mes == D("0.00")


def test_s46_proyeccion_mantiene_el_ritmo_y_no_cuenta_dias_futuros():
    desde = date(2026, 11, 1)
    hoy = date(2026, 11, 3)
    valores = [
        _valor(date(2026, 11, 1), "100.00"),
        _valor(date(2026, 11, 2), "100.00"),
        _valor(date(2026, 11, 3), "100.01"),
        _valor(date(2026, 11, 4), "999.00"),  # mañana: no entra
    ]
    resultado = dominio.proyeccion_mes(valores, desde, date(2026, 11, 30), hoy)
    assert resultado.total_a_la_fecha == D("300.01")
    assert resultado.dias_transcurridos == 3
    assert resultado.promedio_por_dia == D("100.00")  # 100.00333…
    # 300.01 / 3 × 30 = 3000.1 exacto: se proyecta con el promedio sin redondear.
    assert resultado.proyeccion_mes == D("3000.10")


def test_proyeccion_de_una_sola_fecha():
    resultado = dominio.proyeccion_mes([_valor(DIA, "12.345")], DIA, DIA, DIA)
    assert (resultado.dias_transcurridos, resultado.dias_del_mes) == (1, 1)
    assert resultado.proyeccion_mes == D("12.35")


def test_totales_diarios_y_promedio_por_franja():
    valores = [
        _valor(DIA, "10.00", franja_id=1),
        _valor(DIA, "5.00", franja_id=2, cantidad=2),
        _valor(DIA, "3.00", franja_id=None, concepto="adicional"),
        _valor(DIA + timedelta(days=1), "20.00", franja_id=1),
    ]
    diarios = dominio.totales_diarios(valores)
    assert [d["valor"] for d in diarios] == [D("18.00"), D("20.00")]
    assert [f["franja_id"] for f in diarios[0]["por_franja"]] == [1, 2, None]
    promedios = dominio.promedio_diario_por_franja(valores, 2)
    assert promedios[0] == {
        "franja_id": 1,
        "cantidad_promedio": D("1.00"),
        "valor_promedio": D("15.00"),
    }
    assert dominio.promedio_diario_por_franja(valores, 0)[0]["valor_promedio"] is None


def test_consumo_sin_datos_da_listas_vacias():
    assert dominio.totales_diarios([]) == []
    assert dominio.agrupar_consumo([], "area") == []
    assert dominio.residentes_por_dia_y_comida([]) == []
    assert dominio.promedio_diario_por_franja([], 30) == []


def test_agrupa_por_piso_y_area_y_residentes_con_impuesto():
    valores = [
        _valor(total="10.00", servicio_id=4, area="hospitalizacion"),
        _valor(total="7.00", servicio_id=None, area="urgencias"),
        _valor(
            total="10.80",
            subtotal="10.00",
            impuesto="0.80",
            concepto="residente",
            servicio_id=None,
            area="hospitalizacion",
        ),
    ]
    assert dominio.agrupar_consumo(valores, "servicio_id")[-1]["servicio_id"] is None
    por_area = {f["area"]: f["valor"] for f in dominio.agrupar_consumo(valores, "area")}
    assert por_area == {"hospitalizacion": D("20.80"), "urgencias": D("7.00")}
    residentes = dominio.residentes_por_dia_y_comida(valores)
    assert len(residentes) == 1
    assert (residentes[0]["subtotal"], residentes[0]["impuesto"]) == (D("10.00"), D("0.80"))


# --- Presupuesto (CL-05) --------------------------------------------------------------


def _liq(periodo_id, anio, tipo, total):
    return LiquidacionPeriodo(periodo_id, anio, date(anio, 1, 1), date(anio, 1, 31), tipo, D(total))


@pytest.mark.parametrize("orden", [1, -1])
def test_cl05_periodo_con_provisional_y_final_cuenta_solo_la_final(orden):
    liquidaciones = [_liq(1, 2026, "provisional", "100.00"), _liq(1, 2026, "final", "120.00")]
    assert dominio.ejecutado_por_anio(liquidaciones[::orden]) == {2026: D("120.00")}


def test_cl05_varias_vigencias_con_periodo_abierto_y_saldo():
    vigencias = [
        VigenciaPresupuestal(2027, D("1000.00")),
        VigenciaPresupuestal(2026, D("500.00")),
    ]
    liquidaciones = [
        _liq(1, 2026, "final", "200.10"),
        _liq(2, 2026, "final", "100.20"),
        _liq(3, 2027, "provisional", "50.005"),  # periodo abierto
    ]
    filas = dominio.ejecucion_presupuesto(vigencias, liquidaciones)
    assert [f["anio"] for f in filas] == [2026, 2027]
    assert (filas[0]["ejecutado"], filas[0]["saldo"]) == (D("300.30"), D("199.70"))
    assert filas[0]["porcentaje_ejecutado"] == D("60.06")
    # Saldo sin redondear: 1000 − 50.005 = 949.995 → 950.00 (mitad hacia arriba).
    assert (filas[1]["ejecutado"], filas[1]["saldo"]) == (D("50.01"), D("950.00"))


def test_cl05_saldo_negativo_si_se_supera_la_vigencia_y_vigencia_cero():
    filas = dominio.ejecucion_presupuesto(
        [VigenciaPresupuestal(2026, D("100")), VigenciaPresupuestal(2027, D("0"))],
        [_liq(1, 2026, "final", "150"), _liq(2, 2027, "provisional", "10")],
    )
    assert filas[0]["saldo"] == D("-50.00")
    assert filas[1]["porcentaje_ejecutado"] is None  # vigencia en 0: sin división


def test_cl05_vigencia_sin_liquidaciones():
    filas = dominio.ejecucion_presupuesto([VigenciaPresupuestal(2026, D("100"))], [])
    assert filas[0]["ejecutado"] == D("0.00") and filas[0]["saldo"] == D("100.00")
    assert filas[0]["porcentaje_ejecutado"] == D("0.00")


# --- Fotos (CL-06, D6) ----------------------------------------------------------------

ACT, CIE, APR = dominio.MOMENTO_ACTUAL, dominio.MOMENTO_CIERRE, dominio.MOMENTO_APROBACION


@pytest.mark.parametrize(
    ("existentes", "momento", "esperada"),
    [
        ([], ACT, dominio.INSERTAR),
        ([ACT], ACT, dominio.ACTUALIZAR),  # una sola foto actual: no crece al consultar
        ([ACT], CIE, dominio.INSERTAR),
        ([ACT, CIE], CIE, dominio.OMITIR),  # re-entrega de periodo_cerrado
        ([ACT, CIE], ACT, dominio.OMITIR),  # tras el cierre ya no se refresca
        ([CIE], APR, dominio.INSERTAR),
        ([], APR, dominio.INSERTAR),  # aprobado sin foto de cierre previa
        ([CIE, APR], APR, dominio.OMITIR),  # re-entrega de periodo_aprobado
        ([CIE, APR], CIE, dominio.OMITIR),  # aprobado: inmutable
        ([APR], ACT, dominio.OMITIR),
    ],
)
def test_cl06_d6_accion_foto(existentes, momento, esperada):
    assert dominio.accion_foto(existentes, momento) == esperada


def test_accion_foto_rechaza_momento_desconocido():
    with pytest.raises(ValueError):
        dominio.accion_foto([], "otro")
