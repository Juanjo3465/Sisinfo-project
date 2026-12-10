"""Fixtures de las pruebas de `liquidacion` con MySQL [LT 13.2].

`servicio_prestado` y `periodo` tienen FK a tablas de otros paquetes (dieta, ajuste, contrato…).
Para probar solo la liquidación, las filas se insertan con `FOREIGN_KEY_CHECKS=0` en la misma
conexión y se restaura a 1 antes de seguir: las consultas no dependen de esos padres.
"""

from __future__ import annotations

import itertools
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Usuario
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.liquidacion import dominio
from sgda.modulos.liquidacion.api import router
from sgda.modulos.liquidacion.modelos import ServicioPrestado
from sgda.modulos.parametros.modelos import Costo, Franja, Impuesto, MenuDieta, Periodo
from sgda.modulos.programacion.modelos import Seccion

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
    valor_unitario: str | None = None,
    menu_dieta_id: int = 1,
) -> int:
    """Una fila de `servicio_prestado`. Con `valor_unitario`, el valor y el impuesto salen de
    `dominio.calcular_linea` (5 decimales); si no, `valor` es el de la línea ya hecha."""
    n = next(_contador)
    if valor_unitario is not None:
        unitario = Decimal(valor_unitario)
        valor_linea, valor_imp = dominio.calcular_linea(cantidad, unitario, Decimal(impuesto))
    else:
        valor_linea = Decimal(valor)
        unitario = valor_linea / cantidad
        valor_imp = valor_linea * Decimal(impuesto) / 100
    db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    fila = ServicioPrestado(
        periodo_id=periodo_id,
        fecha=fecha,
        franja_id=franja_id,
        area_id=area_id,
        servicio_id=servicio_id,
        concepto=concepto,
        subcategoria=subcategoria,
        menu_dieta_id=menu_dieta_id,
        solicitante=solicitante,
        origen=origen,
        cantidad=cantidad,
        costo_id=1,
        valor_unitario=unitario,
        valor=valor_linea,
        impuesto_porcentaje=Decimal(impuesto),
        valor_impuesto=valor_imp,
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


def _sin_fk(db, fila) -> None:
    """Inserta `fila` sin exigir sus padres (otros paquetes) y vuelve a activar las FK."""
    db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    db.add(fila)
    db.flush()
    db.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def crear_catalogos_liquidacion(
    db,
    *,
    menus=(1,),
    franja_id: int = 1,
    seccion_id: int = 1,
    servicio_id: int = 1,
) -> None:
    """Padres que `servicio_prestado` sí necesita con FK activas al correr un manejador.

    El resto de padres (periodo, costo, comida, dieta…) se insertan sin FK porque
    pertenecen a otros paquetes; los de aquí también se insertan así, pero deben
    existir de verdad para que el `INSERT` real del manejador no viole la FK."""
    _sin_fk(
        db,
        Franja(
            id=franja_id,
            contrato_id=1,
            tipo="normal",
            nombre="Almuerzo",
            orden=franja_id,
            aplica_a="ambos",
            activa=True,
        ),
    )
    for menu_id in menus:
        _sin_fk(
            db,
            MenuDieta(
                id=menu_id,
                contrato_id=1,
                categoria="dieta",
                nombre=f"Dieta {menu_id}",
                disponible_desde=date(2026, 1, 1),
                motivo="prueba",
            ),
        )
    _sin_fk(
        db,
        Seccion(
            id=seccion_id,
            servicio_id=servicio_id,
            codigo=f"S{seccion_id}",
            nombre="Sección",
            asignada_a_mano=False,
        ),
    )


def crear_usuario(db, id_: int, usuario: str | None = None) -> int:
    """Un usuario sintético con ese id (lo referencian trabajos y `solicitado_por`)."""
    _sin_fk(
        db,
        Usuario(
            id=id_,
            usuario=usuario or f"usuario{id_}",
            nombre_completo="Usuario de prueba",
            documento=f"S-{id_}",
            correo=f"usuario{id_}@example.test",
            rol_id=1,
            estado="activo",
            acceso_desde=date(2026, 1, 1),
            contrasena_hash="no-usar",
            contrasena_cambiada_en=datetime(2026, 1, 1),
            debe_cambiar_contrasena=False,
            creado_en=datetime(2026, 1, 1),
        ),
    )
    return id_


def crear_costo(db, valor: str, *, menu_dieta_id: int = 1, franja_id: int = 1) -> int:
    fila = Costo(
        menu_dieta_id=menu_dieta_id,
        franja_id=franja_id,
        valor=Decimal(valor),
        vigente_desde=date(2026, 1, 1),
        motivo="prueba",
        registrado_por=1,
        registrado_en=datetime(2026, 1, 1),
    )
    _sin_fk(db, fila)
    return fila.id


def crear_impuesto(db, porcentaje: str, concepto: str = "menu_medico") -> None:
    _sin_fk(
        db,
        Impuesto(
            concepto=concepto,
            nombre="IVA",
            porcentaje=Decimal(porcentaje),
            vigente_desde=date(2026, 1, 1),
            motivo="prueba",
            registrado_por=1,
            registrado_en=datetime(2026, 1, 1),
        ),
    )


def crear_comida(
    db,
    fecha: date,
    *,
    estado_convenio: str = "dentro",
    marcacion_id: int | None = None,
    medico_id: int = 1,
    franja_id: int = 1,
) -> int:
    fila = ComidaMedico(
        medico_id=medico_id,
        fecha=fecha,
        franja_id=franja_id,
        menu_dieta_id=1,
        menu_de_convenio=True,
        origen="sistema",
        estado_convenio=estado_convenio,
        marcacion_id=marcacion_id,
        registrada_por=1,
        registrada_en=datetime(2026, 3, 1),
    )
    _sin_fk(db, fila)
    return fila.id


@pytest.fixture
def entorno(fabrica_sesion_pruebas, esquema_creable):
    return fabrica_sesion_pruebas


@pytest.fixture
def cliente(fabrica_sesion_pruebas, esquema_creable):
    # El rol de hotelería tiene id 1: debe existir para la FK de `trabajo.creado_por`.
    with fabrica_sesion_pruebas() as db, db.begin():
        crear_usuario(db, hoteleria().id, hoteleria().usuario)

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    app.dependency_overrides[usuario_actual] = hoteleria
    return app, TestClient(app)
