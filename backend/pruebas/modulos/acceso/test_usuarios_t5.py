"""Pruebas de edición, desactivación y restablecimiento Admin TI [API 15], [guía P1 T5]."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core import eventos
from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.modelos import EventoPendiente, ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.correo import correo_servicio
from sgda.modulos.acceso.modelos import (
    CambioUsuario,
    EnlaceRecuperacion,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
)


@pytest.fixture
def app_admin_usuarios(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.eventos.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.acceso.manejadores  # noqa: F401 - registra manejadores de correo
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitacora

    correo_servicio.limpiar_buzon()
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
        r_enf = Rol(
            codigo="enfermeria",
            nombre="Enfermería",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/enfermeria/dietas",
        )
        db.add_all([r_admin, r_nut, r_enf])
        db.flush()

        r_nut_lider = Rol(
            codigo="nutricion_lider",
            nombre="Nutrición · líder",
            rol_base_id=r_nut.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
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
        p_crear_rol = Permiso(
            codigo="usuarios.crear_de_su_rol",
            accion="Crear usuarios de su rol",
            reservado_lider=True,
            otorgable=False,
        )
        p_cancelar = Permiso(
            codigo="dietas.cancelar",
            accion="Cancelar dietas",
            reservado_lider=False,
            otorgable=True,
            rol_base_permitido="nutricion",
        )
        db.add_all([p_admin, p_crear_rol, p_cancelar])
        db.flush()

        db.add_all(
            [
                RolPermiso(rol_id=r_admin.id, permiso_id=p_admin.id),
                RolPermiso(rol_id=r_nut_lider.id, permiso_id=p_crear_rol.id),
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
        ahora = datetime(2026, 1, 1)
        db.add_all(
            [
                Usuario(
                    usuario="rgomez",
                    nombre_completo="Rafael Gómez",
                    documento="8001",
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
                    usuario="mlopez",
                    nombre_completo="María López",
                    documento="8002",
                    correo="mlopez@example.test",
                    rol_id=r_nut_lider.id,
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
                    documento="8003",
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


def _login(cliente: TestClient, usuario: str, clave: str = "ClaveInicial123") -> str:
    r = cliente.post("/auth/login", json={"usuario": usuario, "clave": clave})
    assert r.status_code == 200
    return cliente.cookies.get("sgda_csrf")


def test_lider_no_puede_editar_desactivar_reactivar_ni_restablecer(
    app_admin_usuarios, fabrica_sesion_pruebas
):
    c_lider = TestClient(app_admin_usuarios)
    csrf = _login(c_lider, "mlopez")
    with fabrica_sesion_pruebas() as db:
        u = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()

    assert (
        c_lider.patch(
            f"/usuarios/{u.id}",
            headers={"X-CSRF-Token": csrf},
            json={"cargo": "X", "version": u.version, "motivo": "Intento líder"},
        ).status_code
        == 403
    )
    assert (
        c_lider.post(
            f"/usuarios/{u.id}/desactivar",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "lider-des"},
            json={"motivo": "Intento líder"},
        ).status_code
        == 403
    )
    assert (
        c_lider.post(
            f"/usuarios/{u.id}/reactivar",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "lider-rea"},
        ).status_code
        == 403
    )
    assert (
        c_lider.post(
            f"/usuarios/{u.id}/restablecer-contrasena",
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": "lider-res"},
            json={"modo": "enlace", "motivo": "Intento líder"},
        ).status_code
        == 403
    )


def test_editar_usuario_y_concurrencia(app_admin_usuarios, fabrica_sesion_pruebas):
    c_admin = TestClient(app_admin_usuarios)
    csrf = _login(c_admin, "rgomez")
    with fabrica_sesion_pruebas() as db:
        u = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()
        uid, v_ini = u.id, u.version

    # Edición simple + permisos_extra
    r1 = c_admin.patch(
        f"/usuarios/{uid}",
        headers={"X-CSRF-Token": csrf},
        json={
            "cargo": "Nutricionista Senior",
            "permisos_extra": ["dietas.cancelar"],
            "version": v_ini,
            "motivo": "Caso 101 mesa de ayuda",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["cargo"] == "Nutricionista Senior"
    assert r1.json()["permisos_extra"] == ["dietas.cancelar"]
    v2 = r1.json()["version"]
    assert v2 > v_ini

    # Conflicto 409 con versión vieja
    r_409 = c_admin.patch(
        f"/usuarios/{uid}",
        headers={"X-CSRF-Token": csrf},
        json={"cargo": "Otro", "version": v_ini, "motivo": "Vieja versión"},
    )
    assert r_409.status_code == 409
    assert r_409.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE


def test_desactivar_cierra_sesiones_y_reactivar_permite_ingreso(
    app_admin_usuarios, fabrica_sesion_pruebas
):
    c_admin = TestClient(app_admin_usuarios)
    csrf_admin = _login(c_admin, "rgomez")
    c_npardo = TestClient(app_admin_usuarios)
    _login(c_npardo, "npardo")
    assert c_npardo.get("/auth/me").status_code == 200

    with fabrica_sesion_pruebas() as db:
        admin_id = db.execute(select(Usuario.id).where(Usuario.usuario == "rgomez")).scalar_one()
        npardo_id = db.execute(select(Usuario.id).where(Usuario.usuario == "npardo")).scalar_one()

    # Autodesactivación -> 409
    r_self = c_admin.post(
        f"/usuarios/{admin_id}/desactivar",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "self-des"},
        json={"motivo": "Prueba"},
    )
    assert r_self.status_code == 409

    # Desactivar a npardo -> cierra su sesión en la misma transacción
    r_des = c_admin.post(
        f"/usuarios/{npardo_id}/desactivar",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "des-npardo"},
        json={"motivo": "Fin de contrato"},
    )
    assert r_des.status_code == 200
    assert r_des.json()["estado"] == "desactivado"
    assert c_npardo.get("/auth/me").status_code == 401
    r_403 = c_npardo.post("/auth/login", json={"usuario": "npardo", "clave": "ClaveInicial123"})
    assert r_403.status_code == 403

    # Reactivar -> vuelve a ingresar
    r_rea = c_admin.post(
        f"/usuarios/{npardo_id}/reactivar",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "rea-npardo"},
    )
    assert r_rea.status_code == 200
    assert r_rea.json()["estado"] == "activo"
    r_ok = c_npardo.post("/auth/login", json={"usuario": "npardo", "clave": "ClaveInicial123"})
    assert r_ok.status_code == 200


def test_admin_restablecer_enlace_y_temporal_d2(app_admin_usuarios, fabrica_sesion_pruebas):
    c_admin = TestClient(app_admin_usuarios)
    csrf_admin = _login(c_admin, "rgomez")
    c_npardo = TestClient(app_admin_usuarios)
    _login(c_npardo, "npardo")

    with fabrica_sesion_pruebas() as db:
        npardo_id = db.execute(select(Usuario.id).where(Usuario.usuario == "npardo")).scalar_one()

    # Modo enlace
    r_enlace = c_admin.post(
        f"/usuarios/{npardo_id}/restablecer-contrasena",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "res-enlace"},
        json={"modo": "enlace", "motivo": "Solicitud por correo"},
    )
    assert r_enlace.status_code == 200
    assert r_enlace.json() == {"ok": True, "modo": "enlace"}
    assert c_npardo.get("/auth/me").status_code == 401

    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    with fabrica_sesion_pruebas() as db:
        assert len(db.execute(select(EnlaceRecuperacion)).scalars().all()) == 1

    # Modo temporal (D2 alternativa: se envía por correo, no en la respuesta HTTP)
    r_temp = c_admin.post(
        f"/usuarios/{npardo_id}/restablecer-contrasena",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "res-temp"},
        json={"modo": "temporal", "motivo": "Caso 4521 mesa de ayuda"},
    )
    assert r_temp.status_code == 200
    assert r_temp.json() == {"ok": True, "modo": "temporal"}
    assert "contrasena" not in r_temp.json()

    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    assert len(correo_servicio.buzon_pruebas) == 2
    assert correo_servicio.buzon_pruebas[1].asunto == "SGDA · Contraseña temporal"

    with fabrica_sesion_pruebas() as db:
        evs = db.execute(select(EventoPendiente)).scalars().all()
        assert len(evs) == 2
        ev_temp = evs[1]
        assert ev_temp.datos["es_temporal"] is True
        cambios = (
            db.execute(select(CambioUsuario).where(CambioUsuario.accion == "restablecimiento"))
            .scalars()
            .all()
        )
        assert len(cambios) == 2

    cuerpo = correo_servicio.buzon_pruebas[1].cuerpo
    clave_temp = cuerpo.split(": ")[-1].strip()
    r_login_temp = c_npardo.post("/auth/login", json={"usuario": "npardo", "clave": clave_temp})
    assert r_login_temp.status_code == 200
    assert r_login_temp.json()["debe_cambiar_contrasena"] is True


def test_proteccion_sistema_autocambio_rol_y_limpieza_permisos(
    app_admin_usuarios, fabrica_sesion_pruebas
):
    c_admin = TestClient(app_admin_usuarios)
    csrf_admin = _login(c_admin, "rgomez")

    with fabrica_sesion_pruebas() as db:
        r_admin = db.execute(select(Rol).where(Rol.codigo == "admin_ti")).scalar_one()
        u_rgomez = db.execute(select(Usuario).where(Usuario.usuario == "rgomez")).scalar_one()
        u_npardo = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()
        u_sys = Usuario(
            usuario="sistema",
            nombre_completo="Sistema SGDA",
            documento="000",
            correo="sistema@example.test",
            rol_id=r_admin.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash=hash_contrasena("ClaveSistema123"),
            contrasena_cambiada_en=datetime(2026, 1, 1),
            debe_cambiar_contrasena=False,
            creado_en=datetime(2026, 1, 1),
            version=1,
        )
        db.add(u_sys)
        db.commit()
        sys_id = u_sys.id
        rgomez_id, rgomez_v = u_rgomez.id, u_rgomez.version
        npardo_id, npardo_v = u_npardo.id, u_npardo.version

    # 1. Usuario sistema excluido de GET /usuarios y protegido contra escritura (409)
    r_list = c_admin.get("/usuarios")
    assert r_list.status_code == 200
    assert all(u["usuario"] != "sistema" for u in r_list.json()["elementos"])

    for idx, (metodo, ruta, payload) in enumerate(
        (
            ("patch", f"/usuarios/{sys_id}", {"cargo": "Otro", "version": 1, "motivo": "Intento"}),
            ("post", f"/usuarios/{sys_id}/desactivar", {"motivo": "Intento desactivar"}),
            ("post", f"/usuarios/{sys_id}/reactivar", {"motivo": "Intento reactivar"}),
            (
                "post",
                f"/usuarios/{sys_id}/restablecer-contrasena",
                {"modo": "enlace", "motivo": "Intento restablecer"},
            ),
        )
    ):
        resp = getattr(c_admin, metodo)(
            ruta,
            headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": f"prueba-sys-{idx}"},
            json=payload,
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["codigo"] == Codigos.OPERACION_NO_PERMITIDA

    # 2. Admin TI no puede cambiar su propio rol -> 409 operacion_no_permitida
    r_self_rol = c_admin.patch(
        f"/usuarios/{rgomez_id}",
        headers={"X-CSRF-Token": csrf_admin},
        json={"rol": "nutricion", "version": rgomez_v, "motivo": "Auto cambio de rol"},
    )
    assert r_self_rol.status_code == 409
    assert r_self_rol.json()["error"]["codigo"] == Codigos.OPERACION_NO_PERMITIDA

    # 3. Cambio de rol sin permisos_extra limpia los incompatibles automáticamente
    r_dar_perm = c_admin.patch(
        f"/usuarios/{npardo_id}",
        headers={"X-CSRF-Token": csrf_admin},
        json={
            "permisos_extra": ["dietas.cancelar"],
            "version": npardo_v,
            "motivo": "Otorga permiso en nutricion",
        },
    )
    assert r_dar_perm.status_code == 200
    assert r_dar_perm.json()["permisos_extra"] == ["dietas.cancelar"]

    r_cambio_rol = c_admin.patch(
        f"/usuarios/{npardo_id}",
        headers={"X-CSRF-Token": csrf_admin},
        json={
            "rol": "enfermeria",
            "version": r_dar_perm.json()["version"],
            "motivo": "Traslado a enfermeria",
        },
    )
    assert r_cambio_rol.status_code == 200
    assert r_cambio_rol.json()["rol"]["codigo"] == "enfermeria"
    assert r_cambio_rol.json()["permisos_extra"] == []

    # 4. Desactivar/reactivar idempotentes no duplican historial
    c_admin.post(
        f"/usuarios/{npardo_id}/desactivar",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "prueba-desact-1"},
        json={"motivo": "Salida temporal"},
    )
    c_admin.post(
        f"/usuarios/{npardo_id}/desactivar",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "prueba-desact-2"},
        json={"motivo": "Repetida"},
    )
    with fabrica_sesion_pruebas() as db:
        desact = (
            db.execute(select(CambioUsuario).where(CambioUsuario.accion == "desactivacion"))
            .scalars()
            .all()
        )
        assert len(desact) == 1
