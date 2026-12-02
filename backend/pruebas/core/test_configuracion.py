"""Pruebas de /configuracion y parámetros [API 2], [MD 14], [D2], [S-16], [S-27],
[guía B1 T15]."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core import configuracion
from sgda.core.configuracion import ErrorConfiguracion, Parametros, valor
from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso import servicio
from sgda.modulos.acceso.modelos import Rol, Usuario

PERM = {
    "sesion": "configuracion.editar_sesion",
    "nutricion": "configuracion.editar_nutricion",
    "hoteleria": "configuracion.editar_hoteleria",
}


def _seed_usuario(db, usuario="editor", rol="admin_ti", documento="1") -> tuple[int, int]:
    r = Rol(
        codigo=rol, nombre=rol, es_lider=False, descripcion="-", alcance="-", pantalla_inicio="/"
    )
    db.add(r)
    db.flush()
    u = Usuario(
        usuario=usuario,
        nombre_completo=usuario.title(),
        documento=documento,
        correo=f"{usuario}@e.test",
        rol_id=r.id,
        estado="activo",
        acceso_desde=date(2020, 1, 1),
        contrasena_hash="x",
        contrasena_cambiada_en=datetime(2026, 1, 1),
        debe_cambiar_contrasena=False,
        creado_en=datetime(2026, 1, 1),
        version=1,
    )
    db.add(u)
    db.flush()
    return u.id, r.id


def _seed_params(db):
    db.execute(
        text(
            "INSERT INTO parametro_sistema (clave, valor, tipo, permiso_edicion, version) VALUES "
            "('sesion_inactividad_min','10','entero','configuracion.editar_sesion',1), "
            "('peticiones_antelacion_min','30','entero','configuracion.editar_nutricion',1), "
            "('muchas_peticiones_umbral','3','entero','configuracion.editar_nutricion',1), "
            "('peticiones_plazo_entrega_min','30','entero','configuracion.editar_hoteleria',1), "
            "('periodo_duracion_predeterminada','mensual','texto','configuracion.editar_hoteleria',1)"
        )
    )


def _actual(uid, rol, permisos, rol_base=None) -> UsuarioActual:
    return UsuarioActual(
        id=uid,
        usuario="u",
        nombre="U",
        rol=rol,
        rol_base=rol_base,
        es_lider=bool(rol_base),
        permisos=frozenset(permisos),
        sesion_id=1,
    )


@pytest.fixture
def cliente(fabrica_sesion_pruebas, esquema_creable):
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra el gancho de bitácora

    with fabrica_sesion_pruebas() as db:
        uid, _ = _seed_usuario(db)
        _seed_params(db)
        db.commit()

    actual = {"u": _actual(uid, "admin_ti", {PERM["sesion"]})}

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(configuracion.router)
    app.dependency_overrides[usuario_actual] = lambda: actual["u"]

    def _sesion():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion
    return TestClient(app), actual, uid, fabrica_sesion_pruebas


# --- Lectura (fuente única, S-16) -----------------------------------------------


def test_s16_valores_iniciales(cliente):
    _, _, _, fabrica = cliente
    with fabrica() as db:
        assert valor(db, Parametros.SESION_INACTIVIDAD_MIN) == 10
        assert valor(db, Parametros.MUCHAS_PETICIONES_UMBRAL) == 3
        assert valor(db, Parametros.PERIODO_DURACION_PREDETERMINADA) == "mensual"


def test_valor_ausente_falla_claro(cliente):
    _, _, _, fabrica = cliente
    with fabrica() as db, pytest.raises(ErrorConfiguracion):
        valor(db, "clave_que_no_existe")


# --- GET filtra por rol ---------------------------------------------------------


def test_get_filtra_por_rol(cliente):
    cli, actual, uid, _ = cliente
    # admin_ti ve solo la de sesión.
    claves = {e["clave"] for e in cli.get("/configuracion").json()["elementos"]}
    assert claves == {Parametros.SESION_INACTIVIDAD_MIN}
    # nutrición ve las suyas, no la de sesión (ni su existencia).
    actual["u"] = _actual(uid, "nutricion", set())
    claves = {e["clave"] for e in cli.get("/configuracion").json()["elementos"]}
    assert claves == {Parametros.PETICIONES_ANTELACION_MIN, Parametros.MUCHAS_PETICIONES_UMBRAL}
    assert Parametros.SESION_INACTIVIDAD_MIN not in claves


# --- PATCH ----------------------------------------------------------------------


def test_s27_lider_nutricion_edita_antelacion(cliente):
    cli, actual, uid, fabrica = cliente
    actual["u"] = _actual(uid, "nutricion_lider", {PERM["nutricion"]}, rol_base="nutricion")
    r = cli.patch(
        f"/configuracion/{Parametros.PETICIONES_ANTELACION_MIN}",
        json={"valor": 45, "motivo": "Ajuste por contrato", "version": 1},
    )
    assert r.status_code == 200
    assert r.json()["valor"] == 45 and r.json()["version"] == 2
    with fabrica() as db:
        assert valor(db, Parametros.PETICIONES_ANTELACION_MIN) == 45
        fila = db.execute(
            text("SELECT accion, despues FROM bitacora WHERE tabla='parametro_sistema'")
        ).one()
    assert fila.accion == "modificar"  # quedó en la bitácora con su motivo


def test_s27_hoteleria_no_edita_antelacion(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "hoteleria_lider", {PERM["hoteleria"]}, rol_base="hoteleria")
    r = cli.patch(
        f"/configuracion/{Parametros.PETICIONES_ANTELACION_MIN}",
        json={"valor": 45, "motivo": "x", "version": 1},
    )
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == Codigos.SIN_PERMISO


def test_nutricion_no_lider_no_edita(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "nutricion", set())  # ve pero no tiene el permiso reservado
    r = cli.patch(
        f"/configuracion/{Parametros.PETICIONES_ANTELACION_MIN}",
        json={"valor": 45, "motivo": "x", "version": 1},
    )
    assert r.status_code == 403


def test_patch_sin_motivo_da_400(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "admin_ti", {PERM["sesion"]})
    r = cli.patch(
        f"/configuracion/{Parametros.SESION_INACTIVIDAD_MIN}", json={"valor": 15, "version": 1}
    )
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS


def test_patch_version_vieja_da_409(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "admin_ti", {PERM["sesion"]})
    r = cli.patch(
        f"/configuracion/{Parametros.SESION_INACTIVIDAD_MIN}",
        json={"valor": 15, "motivo": "x", "version": 99},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE


def test_valor_fuera_de_rango_da_400(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "admin_ti", {PERM["sesion"]})
    # 0 (< mínimo) y 1000 (> 720) deben fallar.
    for malo in (0, 1000):
        r = cli.patch(
            f"/configuracion/{Parametros.SESION_INACTIVIDAD_MIN}",
            json={"valor": malo, "motivo": "x", "version": 1},
        )
        assert r.status_code == 400


def test_clave_desconocida_da_404(cliente):
    cli, actual, uid, _ = cliente
    actual["u"] = _actual(uid, "admin_ti", {PERM["sesion"]})
    r = cli.patch("/configuracion/no_existe", json={"valor": 1, "motivo": "x", "version": 1})
    assert r.status_code == 404


# --- Cambio en caliente aplica a las sesiones vivas -----------------------------


def test_cambio_inactividad_aplica_a_las_sesiones_vivas(cliente):
    _, _, _, fabrica = cliente
    with fabrica() as db:
        uid, _ = _seed_usuario(db, usuario="npardo", rol="nutricion", documento="7")
        sesion_valor, _ = servicio.crear_sesion(db, uid, "1")
        db.commit()
    from sgda.core.seguridad import hash_token

    ahora = datetime(2026, 1, 1, 12, 0)
    # La sesión lleva 15 min sin uso.
    with fabrica() as db:
        db.execute(
            text("UPDATE sesion SET ultima_actividad_en = :t"), {"t": ahora - timedelta(minutes=15)}
        )
        db.commit()

    th = hash_token(sesion_valor)
    with fabrica() as db:  # inactividad 10 -> 15 > 10 -> vencida
        assert servicio.resolver_sesion(db, th, ahora) is None
    with fabrica() as db:  # se sube el umbral a 20
        db.execute(
            text("UPDATE parametro_sistema SET valor='20' WHERE clave=:c"),
            {"c": Parametros.SESION_INACTIVIDAD_MIN},
        )
        db.commit()
    with fabrica() as db:  # ahora 15 < 20 -> vigente, sin reiniciar nada (sin caché)
        assert servicio.resolver_sesion(db, th, ahora) is not None
