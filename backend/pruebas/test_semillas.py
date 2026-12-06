"""Pruebas de las semillas [LT 13.6], [guía B1 T20]."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from sgda.semillas import Contexto, ErrorSemilla, aplicar

_CLAVE = "clave-de-prueba"


@pytest.fixture
def entorno(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    # El registro de bitácora de las semillas usa su propia sesión.
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _ctx(fabrica, db, entorno="desarrollo") -> Contexto:
    from sgda.core.seguridad import hash_contrasena

    return Contexto(db=db, entorno=entorno, clave_hash=hash_contrasena(_CLAVE))


def _contar(fabrica, tabla) -> int:
    with fabrica() as db:
        return db.execute(text(f"SELECT COUNT(*) FROM {tabla}")).scalar_one()


# --- Idempotencia ---------------------------------------------------------------


def test_doble_ejecucion_no_duplica_ni_sube_version(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    conteos = {t: _contar(entorno, t) for t in ("rol", "permiso", "rol_permiso", "usuario")}
    with entorno() as db:
        version1 = db.execute(
            text("SELECT version FROM parametro_sistema WHERE clave='sesion_inactividad_min'")
        ).scalar_one()

    with entorno() as db:  # segunda corrida: no cambia nada
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    for tabla, n in conteos.items():
        assert _contar(entorno, tabla) == n
    with entorno() as db:
        version2 = db.execute(
            text("SELECT version FROM parametro_sistema WHERE clave='sesion_inactividad_min'")
        ).scalar_one()
    assert version1 == version2
    assert _contar(entorno, "rol") == 11


def test_no_pisa_un_parametro_editado(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core"])
    with entorno() as db:  # TI cambia el valor y sube la version
        db.execute(
            text(
                "UPDATE parametro_sistema SET valor='20', version=2 "
                "WHERE clave='sesion_inactividad_min'"
            )
        )
        db.commit()
    with entorno() as db:  # re-sembrar no pisa lo editado
        aplicar(_ctx(entorno, db), ["core"])
    with entorno() as db:
        fila = db.execute(
            text(
                "SELECT valor, version FROM parametro_sistema WHERE clave='sesion_inactividad_min'"
            )
        ).one()
    assert fila.valor == "20" and fila.version == 2


# --- Dependencias y producción --------------------------------------------------


def test_acceso_sin_core_falla_con_mensaje_claro(entorno):
    with entorno() as db, pytest.raises(ErrorSemilla, match="depende de 'core'"):
        aplicar(_ctx(entorno, db), ["acceso"])


def test_produccion_no_crea_usuarios_demo(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db, entorno="produccion"), ["core", "acceso"])
    with entorno() as db:
        demo = db.execute(
            text("SELECT COUNT(*) FROM usuario WHERE usuario='lmartinez'")
        ).scalar_one()
        sistema = db.execute(
            text("SELECT COUNT(*) FROM usuario WHERE usuario='sistema'")
        ).scalar_one()
    assert demo == 0  # nada de datos de demostración en producción
    assert sistema == 1  # el catálogo y el usuario de sistema sí
    assert _contar(entorno, "rol") == 11


def test_usuario_sistema_es_id_1(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    with entorno() as db:
        uid = db.execute(text("SELECT id FROM usuario WHERE usuario='sistema'")).scalar_one()
    assert uid == 1


# --- Permisos -------------------------------------------------------------------


def test_permiso_reservado_no_esta_en_ningun_rol_no_lider(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    with entorno() as db:
        malos = db.execute(
            text(
                "SELECT r.codigo, p.codigo FROM rol_permiso rp "
                "JOIN rol r ON r.id = rp.rol_id JOIN permiso p ON p.id = rp.permiso_id "
                "WHERE p.reservado_lider = 1 AND r.es_lider = 0"
            )
        ).all()
    assert malos == []


def test_cada_usuario_semilla_tiene_rol_y_pantalla_valida(entorno):
    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    with entorno() as db:
        filas = db.execute(
            text(
                "SELECT u.usuario, r.codigo, r.pantalla_inicio FROM usuario u "
                "JOIN rol r ON r.id = u.rol_id WHERE u.usuario <> 'sistema'"
            )
        ).all()
    assert len(filas) == 11
    for fila in filas:
        assert fila.codigo  # rol válido
        assert fila.pantalla_inicio.startswith("/")  # ruta de inicio válida


def test_usuario_semilla_ingresa_y_me_trae_rol_y_permisos(entorno):
    from sgda.core.seguridad import hash_token
    from sgda.modulos.acceso import servicio

    with entorno() as db:
        aplicar(_ctx(entorno, db), ["core", "acceso"])
    with entorno() as db:
        uid = db.execute(text("SELECT id FROM usuario WHERE usuario='npardo'")).scalar_one()
        sesion_valor, _ = servicio.crear_sesion(db, uid, "1")
        db.commit()
    from sgda.core.tiempo import ahora_utc

    with entorno() as db:
        usuario = servicio.resolver_sesion(db, hash_token(sesion_valor), ahora_utc())
    me = servicio.datos_me(usuario)
    assert me["rol"] == "nutricion"
    assert "dietas.consultar" in me["permisos"]  # por su rol
    assert "dietas.cancelar" in me["permisos"]  # otorgado por usuario (demo)


def test_todos_los_permisos_tienen_accion_en_semilla():
    from sgda.semillas.acceso import _ACCIONES_PERMISO, _PERMISOS

    codigos = {fila[0] for fila in _PERMISOS}
    faltantes = codigos - set(_ACCIONES_PERMISO)
    assert not faltantes, f"Faltan en _ACCIONES_PERMISO: {sorted(faltantes)}"


def test_cli_sin_secreto_falla(monkeypatch):
    from sgda.semillas import __main__

    monkeypatch.delenv("SGDA_SEMILLAS_CLAVE", raising=False)
    # Sin /run/secrets (no existe en el entorno de pruebas): debe fallar con código 2.
    assert __main__.principal(["--grupo", "acceso"]) == 2
