"""Pruebas de sesión, CSRF y permisos [API 1.3], [API 3], [guía B1 T9]."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, SinPermiso, registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import UsuarioActual, exigir_permiso, hash_contrasena, hash_token
from sgda.modulos.acceso import servicio
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Usuario, UsuarioPermiso


def _usuario(nombre: str, rol_id: int, clave_hash: str, documento: str) -> Usuario:
    return Usuario(
        usuario=nombre,
        nombre_completo=nombre.title(),
        documento=documento,
        correo=f"{nombre}@example.test",
        rol_id=rol_id,
        estado="activo",
        acceso_desde=date(2020, 1, 1),
        contrasena_hash=clave_hash,
        contrasena_cambiada_en=datetime(2026, 1, 1),
        debe_cambiar_contrasena=False,
        creado_en=datetime(2026, 1, 1),
        version=1,
    )


@pytest.fixture
def sembrado(fabrica_sesion_pruebas, esquema_creable):
    clave = hash_contrasena("secreta123")
    with fabrica_sesion_pruebas() as db:
        nutricion = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(nutricion)
        db.flush()
        lider = Rol(
            codigo="nutricion_lider",
            nombre="Nutrición · líder",
            rol_base_id=nutricion.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(lider)
        p_consultar = Permiso(
            codigo="dietas.consultar", accion="Consultar", reservado_lider=False, otorgable=False
        )
        p_cancelar = Permiso(
            codigo="dietas.cancelar",
            accion="Cancelar",
            reservado_lider=False,
            otorgable=True,
            rol_base_permitido="nutricion",
        )
        p_reservado = Permiso(
            codigo="configuracion.editar_nutricion",
            accion="Config",
            reservado_lider=True,
            otorgable=False,
        )
        db.add_all([p_consultar, p_cancelar, p_reservado])
        db.flush()
        db.add_all(
            [
                RolPermiso(rol_id=nutricion.id, permiso_id=p_consultar.id),
                RolPermiso(rol_id=lider.id, permiso_id=p_consultar.id),
                RolPermiso(rol_id=lider.id, permiso_id=p_reservado.id),
            ]
        )
        npardo = _usuario("npardo", nutricion.id, clave, "100")
        sinperm = _usuario("nsinperm", nutricion.id, clave, "200")
        db.add_all([npardo, sinperm])
        db.flush()
        db.add(
            UsuarioPermiso(
                usuario_id=npardo.id,
                permiso_id=p_cancelar.id,
                otorgado_por=npardo.id,
                otorgado_en=datetime(2026, 1, 1),
            )
        )
        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
            )
        )
        db.commit()
        ids = {"npardo": npardo.id, "sinperm": sinperm.id}
    return ids


@pytest.fixture
def cliente(sembrado, fabrica_sesion_pruebas, monkeypatch):
    # El resolutor y el logger de seguridad usan su propia sesión: a la de pruebas.
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra el logger

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _sesion_test():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion_test
    return TestClient(app), sembrado


def _cookies_de(fabrica, usuario_id: int) -> dict:
    with fabrica() as db:
        sesion, csrf = servicio.crear_sesion(db, usuario_id, "10.0.0.1")
        db.commit()
    return {"sgda_sesion": sesion, "sgda_csrf": csrf}


# --- Sesión ---------------------------------------------------------------------


def test_sin_cookie_da_401(cliente):
    cli, _ = cliente
    r = cli.get("/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["codigo"] == Codigos.SIN_SESION


def test_login_ok_pone_cookie_y_malo_da_401(cliente):
    cli, _ = cliente
    r = cli.post("/auth/login", json={"usuario": "npardo", "clave": "secreta123"})
    assert r.status_code == 200
    assert "sgda_sesion" in r.cookies
    malo = cli.post("/auth/login", json={"usuario": "npardo", "clave": "mala"})
    assert malo.status_code == 401
    assert malo.json()["error"]["codigo"] == Codigos.CREDENCIALES_INVALIDAS


def test_me_devuelve_los_campos_de_api3(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cli.cookies.update(_cookies_de(fabrica_sesion_pruebas, ids["npardo"]))
    r = cli.get("/auth/me")
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) >= {"id", "usuario", "nombre", "rol", "rol_base", "es_lider", "permisos"}
    assert cuerpo["rol"] == "nutricion"
    assert cuerpo["rol_base"] is None
    assert cuerpo["es_lider"] is False
    assert cuerpo["debe_cambiar_contrasena"] is False  # aditivo (D1, Opción A)
    # npardo tiene dietas.cancelar por usuario_permiso.
    assert "dietas.cancelar" in cuerpo["permisos"]
    assert "dietas.consultar" in cuerpo["permisos"]


def test_usuario_sin_permiso_otorgado_no_lo_tiene(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cli.cookies.update(_cookies_de(fabrica_sesion_pruebas, ids["sinperm"]))
    r = cli.get("/auth/me")
    assert r.status_code == 200
    assert "dietas.cancelar" not in r.json()["permisos"]


def test_post_sin_csrf_da_403(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cli.cookies.update(_cookies_de(fabrica_sesion_pruebas, ids["npardo"]))
    r = cli.post("/auth/logout")  # POST con sesión pero sin X-CSRF-Token
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == Codigos.CSRF_INVALIDO


def test_sesion_no_guarda_el_valor_de_la_cookie(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cookies = _cookies_de(fabrica_sesion_pruebas, ids["npardo"])
    with fabrica_sesion_pruebas() as db:
        fila = db.execute(text("SELECT token_hash FROM sesion")).one()
    guardado = fila.token_hash
    assert guardado == hash_token(cookies["sgda_sesion"])  # es el hash
    assert guardado != cookies["sgda_sesion"].encode()  # no el valor
    assert len(guardado) == 32


def test_inactividad_da_401(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cookies = _cookies_de(fabrica_sesion_pruebas, ids["npardo"])
    with fabrica_sesion_pruebas() as db:
        db.execute(
            text("UPDATE sesion SET ultima_actividad_en = :t"),
            {"t": datetime(2026, 1, 1) - timedelta(minutes=20)},
        )
        db.commit()
    cli.cookies.update(cookies)
    r = cli.get("/auth/me")
    assert r.status_code == 401


def test_usuario_desactivado_da_401(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cli.cookies.update(_cookies_de(fabrica_sesion_pruebas, ids["npardo"]))
    assert cli.get("/auth/me").status_code == 200
    with fabrica_sesion_pruebas() as db:
        db.execute(
            text("UPDATE usuario SET estado='desactivado' WHERE id=:i"), {"i": ids["npardo"]}
        )
        db.commit()
    assert cli.get("/auth/me").status_code == 401


# --- Permisos (unitario) --------------------------------------------------------


def _usuario_actual(rol: str, permisos: set[str], es_lider: bool) -> UsuarioActual:
    return UsuarioActual(
        id=1,
        usuario="u",
        nombre="U",
        rol=rol,
        rol_base=None,
        es_lider=es_lider,
        permisos=frozenset(permisos),
        sesion_id=1,
    )


def test_exigir_permiso_reservado_403_a_general_200_a_lider(monkeypatch):
    # Aísla el hook de eventos de seguridad (no debe tocar la BD en este unitario).
    monkeypatch.setattr("sgda.core.seguridad._registradores", [])
    general = _usuario_actual("nutricion", {"dietas.consultar"}, es_lider=False)
    with pytest.raises(SinPermiso):
        exigir_permiso(general, "configuracion.editar_nutricion")
    lider = _usuario_actual(
        "nutricion_lider", {"dietas.consultar", "configuracion.editar_nutricion"}, es_lider=True
    )
    exigir_permiso(lider, "configuracion.editar_nutricion")  # no lanza


def test_un_403_deja_permiso_negado_aunque_el_caso_de_uso_se_revierta(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    from sgda.core.db import caso_de_uso

    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra el logger

    sin_permiso = _usuario_actual("nutricion", set(), es_lider=False)

    @caso_de_uso
    def cuerpo(db):
        exigir_permiso(sin_permiso, "configuracion.editar_nutricion")

    with fabrica_sesion_pruebas() as db, pytest.raises(SinPermiso):
        cuerpo(db)
    with fabrica_sesion_pruebas() as db:
        fila = db.execute(text("SELECT accion FROM bitacora")).one()
    assert fila.accion == "permiso_negado"


# --- CSRF, cookies y sesión nueva ----------------------------------------------


def test_post_con_csrf_correcto_pasa(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cookies = _cookies_de(fabrica_sesion_pruebas, ids["npardo"])
    cli.cookies.update(cookies)
    r = cli.post("/auth/logout", headers={"X-CSRF-Token": cookies["sgda_csrf"]})
    assert r.status_code == 200


def test_post_con_csrf_ajeno_da_403(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cookies = _cookies_de(fabrica_sesion_pruebas, ids["npardo"])
    cli.cookies.update(cookies)
    r = cli.post("/auth/logout", headers={"X-CSRF-Token": "token-de-otra-sesion"})
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == Codigos.CSRF_INVALIDO


def test_cookies_tienen_los_tres_atributos(cliente, monkeypatch):
    # Fuera de desarrollo las cookies llevan Secure (en dev se omite a propósito).
    monkeypatch.setattr("sgda.core.seguridad.ajustes_es_desarrollo", lambda: False)
    cli, _ = cliente
    r = cli.post("/auth/login", json={"usuario": "npardo", "clave": "secreta123"})
    assert r.status_code == 200
    cookies = {c.split("=", 1)[0]: c.lower() for c in r.headers.get_list("set-cookie")}
    sesion = cookies["sgda_sesion"]
    assert "httponly" in sesion and "secure" in sesion and "samesite=strict" in sesion
    # El token CSRF debe ser legible por el frontend (no HttpOnly), pero igual Secure.
    csrf = cookies["sgda_csrf"]
    assert "httponly" not in csrf and "secure" in csrf and "samesite=strict" in csrf


def test_s39_cada_ingreso_crea_sesion_nueva_sin_invalidar_las_previas(
    cliente, fabrica_sesion_pruebas
):
    # Protección contra fijación: token nuevo en cada ingreso. S-39: las sesiones
    # previas NO se invalidan (se permiten sesiones concurrentes en el MVP).
    cli, _ = cliente
    cuerpo = {"usuario": "npardo", "clave": "secreta123"}
    r1 = cli.post("/auth/login", json=cuerpo)
    r2 = cli.post("/auth/login", json=cuerpo)
    assert r1.cookies["sgda_sesion"] != r2.cookies["sgda_sesion"]
    with fabrica_sesion_pruebas() as db:
        total = db.execute(text("SELECT COUNT(*) FROM sesion")).scalar_one()
    assert total == 2


def test_usuario_inexistente_da_el_mismo_401(cliente):
    cli, _ = cliente
    r = cli.post("/auth/login", json={"usuario": "no-existe", "clave": "lo-que-sea"})
    assert r.status_code == 401
    assert r.json()["error"]["codigo"] == Codigos.CREDENCIALES_INVALIDAS


def test_logout_queda_registrado_en_bitacora(cliente, fabrica_sesion_pruebas):
    cli, ids = cliente
    cookies = _cookies_de(fabrica_sesion_pruebas, ids["npardo"])
    cli.cookies.update(cookies)
    r = cli.post("/auth/logout", headers={"X-CSRF-Token": cookies["sgda_csrf"]})
    assert r.status_code == 200
    with fabrica_sesion_pruebas() as db:
        fila = db.execute(
            text("SELECT accion, usuario_id FROM bitacora WHERE accion='cierre_sesion'")
        ).one()
    assert fila.accion == "cierre_sesion"
    assert fila.usuario_id == ids["npardo"]
