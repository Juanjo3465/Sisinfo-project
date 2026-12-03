"""Pruebas de historial de usuarios y consulta de roles [API 15], [guía P1 T6]."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Usuario


@pytest.fixture
def app_roles_historial(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitacora

    clave = hash_contrasena("ClaveInicial123")
    with fabrica_sesion_pruebas() as db:
        r_admin = Rol(
            codigo="admin_ti",
            nombre="Administración TI",
            es_lider=False,
            descripcion="Gestión de usuarios",
            alcance="Todo el sistema",
            pantalla_inicio="/admin/inicio",
        )
        r_nut = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="Nutrición clínica",
            alcance="Todos los pacientes",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add_all([r_admin, r_nut])
        db.flush()
        r_nut_lider = Rol(
            codigo="nutricion_lider",
            nombre="Nutrición · líder",
            rol_base_id=r_nut.id,
            es_lider=True,
            descripcion="Líder de nutrición",
            alcance="Todos los pacientes",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add(r_nut_lider)
        db.flush()

        p_admin = Permiso(
            codigo="usuarios.administrar",
            accion="Administrar usuarios",
            reservado_lider=False,
            otorgable=False,
        )
        p_roles = Permiso(
            codigo="roles.consultar",
            accion="Consultar roles",
            reservado_lider=False,
            otorgable=False,
        )
        p_cons = Permiso(
            codigo="dietas.consultar",
            accion="Consultar dietas",
            reservado_lider=False,
            otorgable=False,
        )
        p_prio = Permiso(
            codigo="prioridad.configurar",
            accion="Configurar prioridad",
            reservado_lider=True,
            otorgable=False,
        )
        db.add_all([p_admin, p_roles, p_cons, p_prio])
        db.flush()
        db.add_all(
            [
                RolPermiso(rol_id=r_admin.id, permiso_id=p_admin.id, alcance="Todo el sistema"),
                RolPermiso(rol_id=r_admin.id, permiso_id=p_roles.id, alcance="Todo el sistema"),
                RolPermiso(rol_id=r_nut.id, permiso_id=p_cons.id, alcance="Solo lo publicado"),
                RolPermiso(rol_id=r_nut_lider.id, permiso_id=p_cons.id, alcance="Todo"),
                RolPermiso(rol_id=r_nut_lider.id, permiso_id=p_prio.id, alcance="Solo líder"),
            ]
        )
        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
            )
        )
        ahora = datetime.now(UTC).replace(tzinfo=None)
        db.add_all(
            [
                Usuario(
                    usuario="rgomez",
                    nombre_completo="Rafael Gómez",
                    documento="9001",
                    correo="rgomez@example.test",
                    rol_id=r_admin.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    creado_en=ahora,
                    version=1,
                ),
                Usuario(
                    usuario="npardo",
                    nombre_completo="Natalia Pardo",
                    documento="9002",
                    correo="npardo@example.test",
                    rol_id=r_nut.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    creado_en=ahora,
                    version=1,
                ),
            ]
        )
        db.commit()

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    return app


def _login(cliente: TestClient, usuario: str) -> str:
    r = cliente.post("/auth/login", json={"usuario": usuario, "clave": "ClaveInicial123"})
    assert r.status_code == 200
    return cliente.cookies.get("sgda_csrf")


def test_permisos_y_filtros_cambios_y_roles(app_roles_historial):
    c_nut = TestClient(app_roles_historial)
    _login(c_nut, "npardo")
    assert c_nut.get("/usuarios/cambios").status_code == 403
    assert c_nut.get("/roles").status_code == 403
    assert c_nut.get("/roles/1").status_code == 403

    c_admin = TestClient(app_roles_historial)
    csrf = _login(c_admin, "rgomez")

    # Filtro desconocido -> 400 filtro_no_permitido
    r_bad = c_admin.get("/usuarios/cambios?inventado=1")
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["codigo"] == Codigos.FILTRO_NO_PERMITIDO

    # Rango > 93 días -> 400 rango_invalido
    hoy = fecha_local(ahora_utc())
    desde_lejos = (hoy - timedelta(days=120)).isoformat()
    r_rango = c_admin.get(f"/usuarios/cambios?desde={desde_lejos}&hasta={hoy.isoformat()}")
    assert r_rango.status_code == 400
    assert r_rango.json()["error"]["codigo"] == Codigos.RANGO_INVALIDO

    # Conteo inicial en GET /roles
    roles = c_admin.get("/roles").json()
    por_codigo = {r["codigo"]: r for r in roles}
    assert por_codigo["nutricion"]["usuarios_activos"] == 1
    assert len(por_codigo["nutricion_lider"]["permisos_reservados_lider"]) == 1

    # Detalle de rol
    r_det = c_admin.get(f"/roles/{por_codigo['nutricion_lider']['id']}")
    assert r_det.status_code == 200
    assert any(p["reservado_lider"] for p in r_det.json()["permisos"])
    assert c_admin.get("/roles/99999").status_code == 404

    # Desactivar npardo -> conteo baja a 0 y aparece en /usuarios/cambios
    lista = c_admin.get("/usuarios?q=npardo").json()["elementos"]
    npardo_id = lista[0]["id"]
    r_des = c_admin.post(
        f"/usuarios/{npardo_id}/desactivar",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "prueba-uno-desactivar"},
        json={"motivo": "Vacaciones"},
    )
    assert r_des.status_code == 200, r_des.text
    roles_tras_des = {r["codigo"]: r for r in c_admin.get("/roles").json()}
    assert roles_tras_des["nutricion"]["usuarios_activos"] == 0

    cambios = c_admin.get("/usuarios/cambios?accion=desactivacion&q=Vacaciones").json()
    assert cambios["total"] == 1
    assert cambios["elementos"][0]["usuario"]["usuario"] == "npardo"
    assert cambios["elementos"][0]["realizado_por"]["usuario"] == "rgomez"

    # Reactivar -> conteo vuelve a 1
    assert (
        c_admin.post(
            f"/usuarios/{npardo_id}/reactivar",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "prueba-uno-reactivar"},
        ).status_code
        == 200
    )
    roles_tras_rea = {r["codigo"]: r for r in c_admin.get("/roles").json()}
    assert roles_tras_rea["nutricion"]["usuarios_activos"] == 1
