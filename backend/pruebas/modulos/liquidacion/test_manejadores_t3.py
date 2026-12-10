"""Manejadores de `liquidacion` contra MySQL 8 [guía P10 T3], [LT 6].

Cada prueba corre el manejador como lo haría el trabajador: dentro de una transacción."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from sgda.modulos.liquidacion import actualizacion, manejadores, servicio
from sgda.modulos.liquidacion.modelos import Liquidacion, LiquidacionResumen, ServicioPrestado

from .conftest import (
    crear_catalogos_liquidacion,
    crear_comida,
    crear_costo,
    crear_impuesto,
    crear_periodo,
    crear_servicio,
)

FECHA = date(2026, 3, 10)


def _filas(entorno):
    with entorno() as db:
        return list(db.scalars(select(ServicioPrestado).order_by(ServicioPrestado.id)))


def _correr(entorno, evento, datos):
    with entorno() as db, db.begin():
        evento(db, datos)


@pytest.fixture
def base(entorno):
    """Un periodo abierto, un costo de 12000.55555 y un impuesto del 8 %."""
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        crear_catalogos_liquidacion(db)
        crear_costo(db, "12000.55555")
        crear_impuesto(db, "8")
    return pid


def test_comida_dentro_con_marcacion_crea_una_fila_liquidable(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, marcacion_id=10)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert fila.clave_origen == f"comida:{comida}"
    assert (fila.concepto, fila.subcategoria, fila.solicitante) == (
        "menu_medico",
        "comida_medico",
        "hoteleria",
    )
    assert fila.liquidable is True and fila.motivo_no_liquidable is None
    assert fila.periodo_id == base
    assert fila.valor == Decimal("12000.55555")
    # 12000.55555 × 8 % = 960.044444 -> 5 decimales: 960.04444
    assert fila.valor_impuesto == Decimal("960.04444")
    assert fila.comida_medico_id == comida


def test_correr_dos_veces_deja_una_sola_fila(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, marcacion_id=10)
    for evento in (manejadores.al_registrar_comida, manejadores.al_modificar_comida):
        _correr(entorno, evento, {"comida_medico_id": comida})
    assert len(_filas(entorno)) == 1


def test_comida_sin_convenio_se_guarda_no_liquidable_y_luego_cambia(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, estado_convenio="sin_convenio", marcacion_id=10)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert (fila.liquidable, fila.motivo_no_liquidable) == (False, "sin_convenio")

    with entorno() as db, db.begin():
        db.execute(
            text("UPDATE comida_medico SET estado_convenio='dentro' WHERE id=:i"), {"i": comida}
        )
    _correr(entorno, manejadores.al_modificar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)  # la misma fila, no una nueva (CL-06)
    assert (fila.liquidable, fila.motivo_no_liquidable) == (True, None)


def test_comida_sin_marcacion_no_es_liquidable(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, marcacion_id=None)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert (fila.liquidable, fila.motivo_no_liquidable) == (False, "sin_marcacion")


def test_modificada_antes_que_registrada_da_el_mismo_resultado(entorno, base):
    """Llegada fuera de orden: el manejador parte del estado actual de la base."""
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, marcacion_id=10)
    _correr(entorno, manejadores.al_modificar_comida, {"comida_medico_id": comida})
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert fila.liquidable is True


def test_comida_anulada_marca_la_fila_como_anulada(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, marcacion_id=10)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    with entorno() as db, db.begin():
        db.execute(
            text("UPDATE comida_medico SET anulada=1, marcacion_id=NULL WHERE id=:i"),
            {"i": comida},
        )
    _correr(entorno, manejadores.al_modificar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert (fila.estado, fila.liquidable) == ("anulado", False)


def test_comida_anulada_sin_fila_previa_no_crea_nada(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA)
        db.execute(text("UPDATE comida_medico SET anulada=1 WHERE id=:i"), {"i": comida})
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    assert _filas(entorno) == []


def test_periodo_aprobado_se_ignora(entorno, base):
    with entorno() as db, db.begin():
        comida = crear_comida(db, FECHA, estado_convenio="sin_convenio", marcacion_id=10)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": comida})
    with entorno() as db, db.begin():
        db.execute(text("UPDATE periodo SET estado='aprobado' WHERE id=:i"), {"i": base})
        db.execute(
            text("UPDATE comida_medico SET estado_convenio='dentro' WHERE id=:i"), {"i": comida}
        )
    _correr(entorno, manejadores.al_modificar_comida, {"comida_medico_id": comida})
    (fila,) = _filas(entorno)
    assert fila.liquidable is False  # nada cambió


def test_sin_costo_vigente_el_evento_falla_para_reintentarse(entorno):
    with entorno() as db, db.begin():
        crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        comida = crear_comida(db, FECHA, marcacion_id=10)
    with pytest.raises(actualizacion.SinPrecio), entorno() as db, db.begin():
        manejadores.al_registrar_comida(db, {"comida_medico_id": comida})
    assert _filas(entorno) == []


def test_comida_fuera_de_todo_periodo_o_inexistente_se_ignora(entorno, base):
    with entorno() as db, db.begin():
        fuera = crear_comida(db, date(2026, 8, 1), marcacion_id=11)
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": fuera})
    _correr(entorno, manejadores.al_registrar_comida, {"comida_medico_id": 99999})
    _correr(entorno, manejadores.al_registrar_comida, {})
    assert _filas(entorno) == []


# --- PERIODO_APROBADO ---------------------------------------------------------------


def _aprobar(entorno, pid):
    with entorno() as db, db.begin():
        db.execute(text("UPDATE periodo SET estado='aprobado' WHERE id=:i"), {"i": pid})


def _finales(entorno):
    with entorno() as db:
        return list(db.scalars(select(Liquidacion).where(Liquidacion.estado == "final")))


def test_periodo_aprobado_crea_la_foto_final_una_sola_vez(entorno):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        crear_servicio(db, pid, FECHA, "1000")
        crear_servicio(db, pid, FECHA, "2000", impuesto="19")
        crear_servicio(db, pid, FECHA, "500", liquidable=False)
    _aprobar(entorno, pid)

    _correr(entorno, manejadores.al_aprobar_periodo, {"periodo_id": pid})
    (final,) = _finales(entorno)
    assert (final.registros, final.total) == (2, Decimal("3380.00"))

    # Dato nuevo después de aprobar + el mismo evento otra vez: la foto no cambia.
    with entorno() as db, db.begin():
        crear_servicio(db, pid, FECHA, "7000")
    _correr(entorno, manejadores.al_aprobar_periodo, {"periodo_id": pid})
    (final,) = _finales(entorno)
    assert (final.registros, final.total) == (2, Decimal("3380.00"))
    with entorno() as db:
        concepto = db.scalars(
            select(LiquidacionResumen).where(LiquidacionResumen.dimension == "concepto")
        ).all()
    assert [(r.valor_dimension, r.registros) for r in concepto] == [("dieta", 2)]


def test_periodo_no_aprobado_o_sin_id_no_crea_foto_final(entorno):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31), estado="en_revision")
    _correr(entorno, manejadores.al_aprobar_periodo, {"periodo_id": pid})
    _correr(entorno, manejadores.al_aprobar_periodo, {})
    assert _finales(entorno) == []
    with entorno() as db, db.begin():
        assert servicio.congelar_liquidacion(db, 99999) == "ignorada"
