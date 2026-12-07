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


def test_e2e_gancho_cargas_rechaza_periodo_aprobado(sembrar_todo, fabrica_sesion_pruebas):
    """Tras sembrar `todo` y conectar el verificador en main/trabajador, una carga de
    B2 con fecha en un periodo aprobado de P2 responde 409 `periodo_aprobado`."""
    from dataclasses import dataclass
    from io import BytesIO

    from sgda.core.errores import Conflicto
    from sgda.core.seguridad import UsuarioActual
    from sgda.main import _conectar_verificador_periodo
    from sgda.modulos.cargas import servicio as cargas_servicio
    from sgda.modulos.parametros import servicio as parametros_servicio

    sembrar_todo()
    _conectar_verificador_periodo()

    with fabrica_sesion_pruebas() as db:
        periodo = db.execute(select(Periodo)).scalar_one()
        fecha_prueba = periodo.desde
        periodo_id = periodo.id
        parametros_servicio.cambiar_estado_periodo(db, periodo_id, "abierto", "cerrando")
        parametros_servicio.cambiar_estado_periodo(db, periodo_id, "cerrando", "en_revision")
        parametros_servicio.cambiar_estado_periodo(db, periodo_id, "en_revision", "aprobado")
        db.commit()

        info = cargas_servicio.periodo_de(db, fecha_prueba)
        assert info is not None
        assert info.id == periodo_id
        assert info.estado == "aprobado"

    @dataclass
    class _LectorPrueba:
        tipo: str = "censo"
        subtipos: tuple[str, ...] = ()
        campos_requeridos: tuple[str, ...] = ("fecha_servicio",)
        campos_opcionales: tuple[str, ...] = ()

        def permiso_cargar(self, subtipo=None) -> str:
            return "cargas.cargar"

        def validar_campos(self, db, campos) -> dict:
            return {}

    cargas_servicio._lectores.setdefault("censo", _LectorPrueba())
    usuario = UsuarioActual(
        id=1,
        usuario="docencia",
        nombre="Docencia",
        rol="docencia",
        rol_base="docencia",
        es_lider=False,
        permisos=frozenset({"cargas.cargar"}),
        sesion_id=1,
    )
    with fabrica_sesion_pruebas() as db:
        try:
            cargas_servicio.crear_carga(
                db,
                usuario,
                tipo="censo",
                subtipo=None,
                campos_crudos={"fecha_servicio": fecha_prueba.isoformat()},
                flujo=BytesIO(b"contenido"),
                nombre_archivo="censo.xlsx",
            )
            raise AssertionError("debió rechazar con 409 periodo_aprobado")
        except Conflicto as e:
            assert e.http == 409
            assert e.codigo == "periodo_aprobado"
