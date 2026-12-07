"""Pruebas del proveedor de resumen de Inicio para Admin TI [API 4], [guía P1 T7]."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.api import router as router_acceso
from sgda.modulos.acceso.modelos import CambioUsuario, Rol, Usuario
from sgda.modulos.inicio import servicio as inicio_servicio
from sgda.modulos.inicio.api import router as router_inicio


@pytest.fixture
def app_panel_admin(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    resumen_previo = {k: list(v) for k, v in inicio_servicio._proveedores_resumen.items()}
    avisos_previos = {k: list(v) for k, v in inicio_servicio._proveedores_avisos.items()}
    inicio_servicio.limpiar_registros()
    from sgda.modulos.acceso import resumen

    inicio_servicio.registrar_resumen("admin_ti", resumen.resumen_admin_ti)
    clave = hash_contrasena("ClaveInicial123")
    with fabrica_sesion_pruebas() as db:
        r_admin = Rol(
            codigo="admin_ti",
            nombre="Administración TI",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/admin/inicio",
        )
        r_nut = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add_all([r_admin, r_nut])
        db.flush()
        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
            )
        )
        ahora = datetime(2026, 6, 1)
        u_admin = Usuario(
            usuario="rgomez",
            nombre_completo="Rafael Gómez",
            documento="9101",
            correo="rgomez@example.test",
            rol_id=r_admin.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            creado_en=ahora,
            version=1,
        )
        u_inactivo = Usuario(
            usuario="mcastro",
            nombre_completo="Mateo Castro",
            documento="9102",
            correo="mcastro@example.test",
            rol_id=r_nut.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            ultimo_ingreso=ahora - timedelta(days=90),
            creado_en=ahora,
            version=1,
        )
        u_des = Usuario(
            usuario="baja",
            nombre_completo="Cuenta Desactivada",
            documento="9103",
            correo="baja@example.test",
            rol_id=r_nut.id,
            estado="desactivado",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            creado_en=ahora,
            version=1,
        )
        u_reciente = Usuario(
            usuario="reciente",
            nombre_completo="Usuario Reciente",
            documento="9104",
            correo="reciente@example.test",
            rol_id=r_nut.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            ultimo_ingreso=None,
            creado_en=ahora_utc().replace(tzinfo=None),
            version=1,
        )
        u_sistema = Usuario(
            usuario="sistema",
            nombre_completo="Sistema SGDA",
            documento="0",
            correo="sistema@example.test",
            rol_id=r_admin.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            ultimo_ingreso=None,
            creado_en=ahora - timedelta(days=90),
            version=1,
        )
        db.add_all([u_admin, u_inactivo, u_des, u_reciente, u_sistema])
        db.flush()
        db.add(
            CambioUsuario(
                usuario_id=u_des.id,
                en=ahora,
                accion="desactivacion",
                detalle={"estado": "desactivado"},
                motivo="Fin de contrato",
                realizado_por=u_admin.id,
            )
        )
        db.commit()

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router_acceso)
    app.include_router(router_inicio)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    try:
        yield app
    finally:
        inicio_servicio.limpiar_registros()
        for rol, fns in resumen_previo.items():
            for fn in fns:
                inicio_servicio.registrar_resumen(rol, fn)
        for rol, fns in avisos_previos.items():
            for fn in fns:
                inicio_servicio.registrar_avisos(rol, fn)


def test_panel_admin_ti_devuelve_bloques(app_panel_admin):
    c = TestClient(app_panel_admin)
    assert (
        c.post("/auth/login", json={"usuario": "rgomez", "clave": "ClaveInicial123"}).status_code
        == 200
    )
    r = c.get("/panel")
    assert r.status_code == 200
    bloques = {b["id"]: b for b in r.json()["bloques"]}
    assert bloques["usuarios_activos"]["valor"] == "3"
    assert bloques["usuarios_activos"]["detalle"] == "1 desactivados"
    assert bloques["sin_actividad_30d"]["valor"] == "1"
    assert bloques["ultimos_cambios"]["valor"] == "1"
    assert bloques["ultimos_cambios"]["detalle"] == "Último: Desactivación (Fin de contrato)"


def test_contrato_interno_resumen_usuarios(app_panel_admin, fabrica_sesion_pruebas):
    from sqlalchemy import select

    from sgda.modulos.acceso import servicio

    with fabrica_sesion_pruebas() as db:
        usuarios = db.execute(select(Usuario)).scalars().all()
        por_nombre = {u.usuario: u for u in usuarios}
        rgomez = por_nombre["rgomez"]
        baja = por_nombre["baja"]

        res_uno = servicio.obtener_usuario_resumen(db, rgomez.id)
        assert res_uno == {
            "id": rgomez.id,
            "usuario": "rgomez",
            "nombre_completo": "Rafael Gómez",
            "estado": "activo",
            "rol": {"codigo": "admin_ti", "nombre": "Administración TI"},
        }
        assert "contrasena_hash" not in res_uno
        assert "documento" not in res_uno
        assert "correo" not in res_uno
        assert servicio.obtener_usuario_resumen(db, 999999) is None

        lote = servicio.obtener_usuarios_resumen(db, [rgomez.id, baja.id, 999999])
        assert set(lote.keys()) == {rgomez.id, baja.id}
        assert lote[baja.id]["estado"] == "desactivado"
        assert lote[baja.id]["rol"] == {"codigo": "nutricion", "nombre": "Nutrición"}
        assert servicio.obtener_usuarios_resumen(db, []) == {}
