"""Fixtures de las pruebas de `liquidacion` con MySQL [LT 13.2].

`servicio_prestado` y `periodo` tienen FK a tablas de otros paquetes (dieta, ajuste, contrato…).
Para probar solo la liquidación, las filas se insertan con `FOREIGN_KEY_CHECKS=0` en la misma
conexión y se restaura a 1 antes de seguir: las consultas no dependen de esos padres.
"""

from __future__ import annotations

import itertools
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.liquidacion.api import router
from sgda.modulos.liquidacion.modelos import ServicioPrestado
from sgda.modulos.parametros.modelos import Periodo

_contador = itertools.count(1)


def hoteleria() -> UsuarioActual:
    return UsuarioActual(
        id=1,
        usuario="uhoteleria",
        nombre="Hotelería",
        rol="hoteleria",
        rol_base="hoteleria",
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )


def otro_rol() -> UsuarioActual:
    return replace(hoteleria(), rol="nutricion", rol_base="nutricion")


def crear_periodo(db, desde: date, hasta: date, estado: str = "abierto", nombre: str = "P") -> int:
    db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    periodo = Periodo(
        contrato_id=1,
        nombre=nombre,
        tipo="mensual",
        desde=desde,
        hasta=hasta,
        estado=estado,
    )
    db.add(periodo)
    db.flush()
    db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    return periodo.id


def crear_servicio(
    db,
    periodo_id: int,
    fecha: date,
    valor: str = "1000",
    *,
    impuesto: str = "0",
    cantidad: int = 1,
    concepto: str = "dieta",
    subcategoria: str = "hospitalizacion",
    franja_id: int = 1,
    area_id: int | None = 1,
    servicio_id: int | None = 1,
    solicitante: str = "nutricion",
    origen: str = "sistema",
    liquidable: bool = True,
    estado: str = "vigente",
) -> int:
    """Una fila de `servicio_prestado`; `valor` es el valor de la línea (cantidad × unitario)."""
    n = next(_contador)
    db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    fila = ServicioPrestado(
        periodo_id=periodo_id,
        fecha=fecha,
        franja_id=franja_id,
        area_id=area_id,
        servicio_id=servicio_id,
        concepto=concepto,
        subcategoria=subcategoria,
        menu_dieta_id=1,
        solicitante=solicitante,
        origen=origen,
        cantidad=cantidad,
        costo_id=1,
        valor_unitario=Decimal(valor) / cantidad,
        valor=Decimal(valor),
        impuesto_porcentaje=Decimal(impuesto),
        valor_impuesto=Decimal(valor) * Decimal(impuesto) / 100,
        liquidable=liquidable,
        motivo_no_liquidable=None if liquidable else "no_entregada",
        tardio=False,
        estado=estado,
        comida_medico_id=n,
        clave_origen=f"comida:{n}",
    )
    db.add(fila)
    db.flush()
    db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    return fila.id


@pytest.fixture
def entorno(fabrica_sesion_pruebas, esquema_creable):
    return fabrica_sesion_pruebas


@pytest.fixture
def cliente(fabrica_sesion_pruebas, esquema_creable):
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    app.dependency_overrides[usuario_actual] = hoteleria
    return app, TestClient(app)
