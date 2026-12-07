"""Pruebas de las semillas del contrato (T6): idempotencia y completitud [guía P2 T6]."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from sgda.core.seguridad import hash_contrasena
from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    Impuesto,
    MenuDieta,
    Periodo,
    VigenciaPresupuestal,
)
from sgda.semillas import Contexto, aplicar


@pytest.fixture
def sembrar_todo(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    """Siembra core + acceso + parametros contra la base de pruebas. Devuelve una
    función que aplica las semillas (para poder correrlas dos veces)."""
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - gancho de bitácora
    import sgda.semillas  # noqa: F401 - registra los grupos

    def aplicar_semillas():
        with fabrica_sesion_pruebas() as db:
            ctx = Contexto(
                db=db,
                entorno="desarrollo",
                clave_hash=hash_contrasena("ClaveSemillaPruebas"),
            )
            aplicar(ctx, ["core", "acceso", "parametros"])

    return aplicar_semillas


def test_semillas_idempotentes(sembrar_todo, fabrica_sesion_pruebas):
    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        contratos_1 = db.scalar(select(func.count()).select_from(Contrato))
        franjas_1 = db.scalar(select(func.count()).select_from(Franja))
        items_1 = db.scalar(select(func.count()).select_from(MenuDieta))
        costos_1 = db.scalar(select(func.count()).select_from(Costo))

    # Segunda corrida: no debe duplicar nada.
    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(Contrato)) == contratos_1
        assert db.scalar(select(func.count()).select_from(Franja)) == franjas_1
        assert db.scalar(select(func.count()).select_from(MenuDieta)) == items_1
        assert db.scalar(select(func.count()).select_from(Costo)) == costos_1


def test_semillas_contrato_completo(sembrar_todo, fabrica_sesion_pruebas):
    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        contrato = db.execute(select(Contrato).filter_by(numero="2026-2030")).scalar_one()
        # 5 vigencias presupuestales.
        vigencias = db.scalar(
            select(func.count())
            .select_from(VigenciaPresupuestal)
            .where(VigenciaPresupuestal.contrato_id == contrato.id)
        )
        assert vigencias == 5
        # 6 franjas normales de pacientes + 4 de médicos.
        normales = (
            db.execute(select(Franja).filter_by(contrato_id=contrato.id, tipo="normal"))
            .scalars()
            .all()
        )
        pacientes = [f for f in normales if f.aplica_a == "pacientes"]
        medicos = [f for f in normales if f.aplica_a == "medicos"]
        assert len(pacientes) == 6
        assert len(medicos) == 4
        # Intermedias generadas (Madrugada, entre consecutivas y Noche).
        intermedias = (
            db.execute(select(Franja).filter_by(contrato_id=contrato.id, tipo="intermedia"))
            .scalars()
            .all()
        )
        assert len(intermedias) >= 3
        assert any(f.nombre == "Madrugada" for f in intermedias)
        # Impuesto 8% para menú de médicos.
        imp = db.execute(select(Impuesto).filter_by(concepto="menu_medico")).scalar_one()
        assert str(imp.porcentaje) == "8.00"
        # Catálogo: al menos las 8 dietas + Nada vía oral + menús médicos + adicionales.
        items = db.execute(select(MenuDieta).filter_by(contrato_id=contrato.id)).scalars().all()
        nombres = {i.nombre for i in items}
        assert "Normal" in nombres
        assert "Nada vía oral" in nombres
        assert "Almuerzo de médicos vegetariano" in nombres  # S-06
        nvo = next(i for i in items if i.nombre == "Nada vía oral")
        assert nvo.sin_servicio is True
        # Periodo inicial abierto.
        periodo = db.execute(select(Periodo).filter_by(contrato_id=contrato.id)).scalar_one()
        assert periodo.estado == "abierto"


def test_semillas_franjas_responden_en_get(sembrar_todo, fabrica_sesion_pruebas):
    # GET /franjas (vía servicio) debe devolver datos completos para P3-P11.
    from datetime import date

    from sgda.modulos.parametros import servicio

    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        franjas = servicio.obtener_franjas_del_dia(db, date(2026, 12, 15))
    nombres = {f["nombre"] for f in franjas}
    assert "Desayuno" in nombres
    # Debe haber franjas de pacientes con corte y franjas intermedias.
    assert any(f.get("corte") for f in franjas)
    assert any(f["tipo"] == "intermedia" for f in franjas)


def test_semillas_catalogo_cambio_periodo_y_no_restaura_ediciones(
    sembrar_todo, fabrica_sesion_pruebas, cliente
):
    from sgda.modulos.parametros.modelos import CambioPeriodo, MenuFranja

    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        periodo = db.execute(select(Periodo)).scalar_one()
        cambios = db.execute(select(CambioPeriodo).filter_by(periodo_id=periodo.id)).scalars().all()
        assert len(cambios) == 1
        assert cambios[0].a_estado == "abierto"

        # Simular que el usuario quitó una franja de la dieta Normal.
        normal = db.execute(select(MenuDieta).filter_by(nombre="Normal")).scalar_one()
        mfs = db.execute(select(MenuFranja).filter_by(menu_dieta_id=normal.id)).scalars().all()
        total_antes = len(mfs)
        db.delete(mfs[0])
        db.commit()

    # Re-correr semillas no debe restaurar la franja eliminada.
    sembrar_todo()
    with fabrica_sesion_pruebas() as db:
        normal = db.execute(select(MenuDieta).filter_by(nombre="Normal")).scalar_one()
        mfs_despues = (
            db.execute(select(MenuFranja).filter_by(menu_dieta_id=normal.id)).scalars().all()
        )
        assert len(mfs_despues) == total_antes - 1

    # GET /menus-dietas devuelve catálogo completo tras sembrar.
    from .conftest import iniciar_sesion

    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")
    r = cliente.get("/menus-dietas")
    assert r.status_code == 200
    assert r.json()["total"] >= 10
