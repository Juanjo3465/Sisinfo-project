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
    with pytest.raises(DatosInvalidos) as e:
        dominio.rango_valido(date(2026, 6, 1), date(2026, 1, 1), campo="hasta")
    assert "hasta" in e.value.campos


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


def test_periodo_aprobado_incluye_detalle_aprobador():
    with pytest.raises(Conflicto) as e:
        dominio.exigir_fecha_no_en_periodo_aprobado(
            dominio.ESTADO_APROBADO, "Noviembre 2026", "por M. Ortega el 2026-12-02 15:10"
        )
    assert "M. Ortega" in e.value.mensaje
    assert "2026-12-02 15:10" in e.value.mensaje


@pytest.mark.parametrize(
    ("estado", "codigo"),
    [
        ("cerrando", Codigos.TAREA_EN_CURSO),
        ("en_revision", Codigos.PERIODO_EN_REVISION),
        ("aprobado", Codigos.PERIODO_APROBADO),
    ],
)
def test_exigir_estado_periodo_abierto_bloquea_no_abiertos(estado, codigo):
    with pytest.raises(Conflicto) as e:
        dominio.exigir_estado_periodo_abierto(estado, "Diciembre 2026")
    assert e.value.codigo == codigo


@pytest.mark.parametrize("estado", [None, "abierto"])
def test_exigir_estado_periodo_abierto_permite(estado):
    dominio.exigir_estado_periodo_abierto(estado, "Diciembre 2026")


@pytest.mark.parametrize(
    ("de_estado", "a_estado"),
    [
        ("abierto", "cerrando"),
        ("cerrando", "en_revision"),
        ("cerrando", "abierto"),
        ("en_revision", "aprobado"),
    ],
)
def test_transicion_periodo_valida(de_estado, a_estado):
    dominio.exigir_transicion_periodo_valida(de_estado, a_estado)


@pytest.mark.parametrize(
    ("de_estado", "a_estado"),
    [
        ("abierto", "en_revision"),
        ("abierto", "aprobado"),
        ("en_revision", "abierto"),
        ("aprobado", "abierto"),
        ("aprobado", "cerrando"),
        ("abierto", "desconocido"),
    ],
)
def test_transicion_periodo_invalida(de_estado, a_estado):
    with pytest.raises(DatosInvalidos):
        dominio.exigir_transicion_periodo_valida(de_estado, a_estado)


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


# --- Validaciones de esquemas Pydantic ------------------------------------------


def test_esquemas_vigencias_sin_anios_duplicados():
    from pydantic import ValidationError

    from sgda.modulos.parametros.esquemas import ContratoEditar, ContratoNuevo

    with pytest.raises(ValidationError):
        ContratoNuevo(
            numero="1",
            contratista="C",
            nombre="N",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2027, 12, 31),
            valor_total=Decimal("100.00"),
            vigencias=[
                {"anio": 2026, "valor": "50.00", "motivo": "A"},
                {"anio": 2026, "valor": "50.00", "motivo": "B"},
            ],
        )

    with pytest.raises(ValidationError):
        ContratoEditar(
            motivo="Ajuste",
            version=1,
            vigencias=[
                {"anio": 2026, "valor": "50.00", "motivo": "A"},
                {"anio": 2026, "valor": "60.00", "motivo": "B"},
            ],
        )


def test_esquemas_periodo_nombre_y_filtros_rango():
    from pydantic import ValidationError

    from sgda.modulos.parametros.esquemas import FiltrosPeriodos, PeriodoNuevo, PeriodoSalida

    p = PeriodoNuevo(desde=date(2026, 12, 1), hasta=date(2026, 12, 31), nombre="   ")
    assert p.nombre is None
    p2 = PeriodoNuevo(desde=date(2026, 12, 1), hasta=date(2026, 12, 31), nombre="  Diciembre  ")
    assert p2.nombre == "Diciembre"

    with pytest.raises(ValidationError):
        FiltrosPeriodos(desde=date(2026, 12, 31), hasta=date(2026, 12, 1))

    assert {"cierre_forma", "cerrado_en", "cerrado_por", "aprobado_en", "aprobado_por"} <= set(
        PeriodoSalida.model_fields
    )


def test_esquemas_t3_t4_validaciones():
    from pydantic import ValidationError

    from sgda.modulos.parametros.esquemas import (
        IncrementoPrevisualizar,
        MenuDietaEditar,
        MenuDietaNuevo,
    )

    with pytest.raises(ValidationError):
        MenuDietaNuevo(
            categoria="dieta",
            nombre="Normal",
            disponible_desde=date(2026, 12, 1),
            motivo="x",
            franjas=[
                {"franja_id": 1, "costo": "100.00000"},
                {"franja_id": 1, "costo": "200.00000"},
            ],
        )

    with pytest.raises(ValidationError):
        MenuDietaEditar(motivo="x", version=1, franjas=[1, 1])

    with pytest.raises(ValidationError):
        IncrementoPrevisualizar(porcentaje=Decimal("-100"), desde=date(2027, 1, 1))

    inc = IncrementoPrevisualizar(porcentaje=Decimal("-10.5"), desde=date(2027, 1, 1))
    assert inc.porcentaje == Decimal("-10.5")

    for cat in ("adicional", "menu_medico"):
        with pytest.raises(ValidationError):
            MenuDietaNuevo(
                categoria=cat,
                nombre="Sin servicio invalido",
                sin_servicio=True,
                disponible_desde=date(2026, 12, 1),
                motivo="x",
            )


def test_esquemas_t5_franjas():
    from sgda.modulos.parametros.esquemas import FiltroFranjas, FranjaEditar

    f = FiltroFranjas(incluir_inactivas=True)
    assert f.incluir_inactivas is True
    fe = FranjaEditar(orden=2, version=1, motivo="Reordenar")
    assert fe.orden == 2
