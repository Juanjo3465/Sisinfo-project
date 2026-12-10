"""Resumen de Inicio y semillas de `liquidacion` contra MySQL 8 [guía P10 T4]."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import func, select

from sgda.core import tiempo
from sgda.core.seguridad import hash_contrasena
from sgda.modulos.inicio import servicio as inicio
from sgda.modulos.liquidacion import resumen
from sgda.modulos.liquidacion.modelos import Liquidacion, ServicioPrestado
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.semillas import Contexto, aplicar

from .conftest import crear_periodo, crear_servicio, hoteleria

HOY = date(2026, 3, 10)


@pytest.fixture
def hoy_fijo(monkeypatch):
    ahora = lambda: datetime(2026, 3, 10, 15, 0, 0)  # noqa: E731
    monkeypatch.setattr(tiempo, "ahora_utc", ahora)
    monkeypatch.setattr(parametros_servicio, "ahora_utc", ahora)


def test_el_resumen_esta_registrado_para_hoteleria():
    assert resumen.resumen_hoteleria in inicio._proveedores_resumen["hoteleria"]


def test_resumen_muestra_el_total_provisional_sin_guardar_nada(entorno, hoy_fijo):
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31), nombre="Marzo 2026")
        crear_servicio(db, pid, HOY, "1000000")
        crear_servicio(db, pid, HOY, "234567.5", impuesto="8")
        crear_servicio(db, pid, HOY, "999", liquidable=False)
    with entorno() as db:
        (bloque,) = resumen.resumen_hoteleria(db, hoteleria())
        # 1.000.000 + 234.567,5 + 18.765,4 = 1.253.332,9 -> 1.253.333
        assert bloque["titulo"] == "Liquidación de Marzo 2026"
        assert bloque["valor"] == "$ 1.253.333"
        assert bloque["detalle"].startswith("Provisional · 2 servicios")
        assert bloque["accion"]["ruta"] == f"/hoteleria/periodos/{pid}/liquidacion"
        assert db.scalar(select(func.count()).select_from(Liquidacion)) == 0


def test_resumen_sin_periodo_del_dia(entorno, hoy_fijo):
    with entorno() as db:
        (bloque,) = resumen.resumen_hoteleria(db, hoteleria())
    assert bloque["valor"] == "—" and bloque["tono"] == "atencion"


def test_semillas_de_liquidacion_son_idempotentes(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    # El periodo semilla se crea con la fecha de hoy: se fija para que cubra diciembre 2026.
    monkeypatch.setattr(tiempo, "ahora_utc", lambda: datetime(2026, 12, 7, 15, 0, 0))
    clave_hash = hash_contrasena("ClaveSemilla#2026")
    todos = ["core", "acceso", "parametros", "convenios", "consumos_medicos", "liquidacion"]
    with fabrica_sesion_pruebas() as db:
        ctx1 = Contexto(db=db, entorno="desarrollo", clave_hash=clave_hash)
        aplicar(ctx1, todos)

    with fabrica_sesion_pruebas() as db:
        filas = db.scalars(select(ServicioPrestado)).all()
        assert filas, "las comidas sembradas deben dar servicios prestados"
        assert any(f.liquidable for f in filas)
        assert any(not f.liquidable for f in filas)
        assert all(f.concepto == "menu_medico" for f in filas)
        total = len(filas)

        ctx2 = Contexto(db=db, entorno="desarrollo", clave_hash=clave_hash)
        aplicar(ctx2, ["liquidacion"])
        assert ctx2.creados == 0
        assert db.scalar(select(func.count()).select_from(ServicioPrestado)) == total
