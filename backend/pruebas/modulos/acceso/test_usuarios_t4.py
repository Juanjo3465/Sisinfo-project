"""Pruebas de consulta y creación de usuarios [API 15], [guía P1 T4]."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from sgda.core import eventos
from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.modelos import EventoPendiente, ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.modulos.acceso import repositorio
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.modelos import (
    CambioUsuario,
    EnlaceRecuperacion,
    Permiso,
    Rol,
    RolPermiso,
    Usuario,
    UsuarioPermiso,
)
from sgda.modulos.auditoria.modelos import Bitacora


@pytest.fixture
def app_usuarios(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.eventos.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.acceso.manejadores  # noqa: F401 - registra manejadores de correo
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitacora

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
        ahora = datetime.utcnow()
        db.add_all(
            [
                Usuario(
                    usuario="rgomez",
                    nombre_completo="Rafael Gómez",
                    documento="6001",
                    correo="rgomez@example.test",
                    rol_id=r_admin.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    ultimo_ingreso=ahora - timedelta(days=2),
                    creado_en=ahora,
                    version=1,
                ),
                Usuario(
                    usuario="mlopez",
                    nombre_completo="María López",
                    documento="6002",
                    correo="mlopez@example.test",
                    rol_id=r_nut_lider.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    ultimo_ingreso=ahora - timedelta(days=5),
                    creado_en=ahora,
                    version=1,
                ),
                Usuario(
                    usuario="mcastro",
                    nombre_completo="Mateo Castro",
                    documento="6004",
                    correo="mcastro@example.test",
                    rol_id=r_nut.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    ultimo_ingreso=ahora - timedelta(days=45),
                    creado_en=ahora,
                    version=1,
                ),
                Usuario(
                    usuario="dsuarez",
                    nombre_completo="Diana Suárez",
                    documento="6003",
                    correo="dsuarez@example.test",
                    rol_id=r_enf.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    ultimo_ingreso=ahora - timedelta(days=1),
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


def test_listar_usuarios_alcance_y_filtros(app_usuarios):
    c_enf = TestClient(app_usuarios)
    _login(c_enf, "dsuarez")
    assert c_enf.get("/usuarios").status_code == 403

    c_lider = TestClient(app_usuarios)
    _login(c_lider, "mlopez")
    r_lider = c_lider.get("/usuarios")
    assert r_lider.status_code == 200
    assert [u["usuario"] for u in r_lider.json()["elementos"]] == ["mlopez", "mcastro"]

    c_admin = TestClient(app_usuarios)
    _login(c_admin, "rgomez")
    assert c_admin.get("/usuarios").json()["total"] == 4
    assert c_admin.get("/usuarios?sin_actividad=30").json()["total"] == 1
    assert c_admin.get("/usuarios?q=Diana").json()["total"] == 1

    # Filtro desconocido -> 400 filtro_no_permitido
    r_bad = c_admin.get("/usuarios?inventado=1")
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_crear_usuario_admin_y_lider_con_idempotencia(app_usuarios, fabrica_sesion_pruebas):
    c_lider = TestClient(app_usuarios)
    csrf_lider = _login(c_lider, "mlopez")

    # Líder intenta crear líder u otro rol -> 403
    for rol_prohibido in ("nutricion_lider", "enfermeria"):
        r_403 = c_lider.post(
            "/usuarios",
            headers={"X-CSRF-Token": csrf_lider, "Idempotency-Key": f"k-{rol_prohibido}"},
            json={
                "usuario": f"u_{rol_prohibido}",
                "nombre_completo": "Usuario Prueba",
                "documento": f"900{rol_prohibido[:2]}",
                "correo": "prueba@example.test",
                "rol": rol_prohibido,
                "acceso_desde": "2026-01-01",
                "motivo": "Prueba alcance líder",
            },
        )
        assert r_403.status_code == 403
        assert r_403.json()["error"]["codigo"] == Codigos.SIN_PERMISO

    # Líder crea usuario de su rol general con dietas.cancelar -> 201 + idempotencia
    cuerpo_ok = {
        "usuario": "npardo",
        "nombre_completo": "Natalia Pardo",
        "documento": "7001",
        "correo": "npardo@example.test",
        "rol": "nutricion",
        "dependencia": "Nutrición clínica",
        "acceso_desde": "2026-01-01",
        "permisos_extra": ["dietas.cancelar"],
        "motivo": "Ingreso al área de nutrición",
    }
    r1 = c_lider.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_lider, "Idempotency-Key": "crear-npardo-1"},
        json=cuerpo_ok,
    )
    assert r1.status_code == 201
    datos1 = r1.json()
    assert datos1["usuario"] == "npardo"
    assert datos1["permisos_extra"] == ["dietas.cancelar"]

    # Repetir con misma Idempotency-Key devuelve la misma respuesta sin duplicar
    r2 = c_lider.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_lider, "Idempotency-Key": "crear-npardo-1"},
        json=cuerpo_ok,
    )
    assert r2.status_code == 201
    assert r2.json()["id"] == datos1["id"]

    # Usuario o documento duplicado -> 409 ya_existe
    r_dup = c_lider.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_lider, "Idempotency-Key": "crear-npardo-dup"},
        json={**cuerpo_ok, "documento": "7099"},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["codigo"] == Codigos.YA_EXISTE

    # Permiso extra inválido para enfermeria -> 400
    c_admin = TestClient(app_usuarios)
    csrf_admin = _login(c_admin, "rgomez")
    r_perm_bad = c_admin.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "crear-enf-bad"},
        json={
            "usuario": "enf2",
            "nombre_completo": "Enfermera Dos",
            "documento": "7002",
            "correo": "enf2@example.test",
            "rol": "enfermeria",
            "acceso_desde": "2026-01-01",
            "permisos_extra": ["dietas.cancelar"],
            "motivo": "Prueba permiso inválido",
        },
    )
    assert r_perm_bad.status_code == 400
    assert r_perm_bad.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Líder no puede ver detalle de dsuarez (enfermeria) -> 404
    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    with fabrica_sesion_pruebas() as db:
        enf = db.execute(select(Usuario).where(Usuario.usuario == "dsuarez")).scalar_one()
        assert c_lider.get(f"/usuarios/{enf.id}").status_code == 404
        assert c_admin.get(f"/usuarios/{enf.id}").status_code == 200

        # Verificar cambio_usuario, usuario_permiso, enlace_recuperacion, evento y bitacora
        assert len(db.execute(select(CambioUsuario)).scalars().all()) == 1
        assert len(db.execute(select(UsuarioPermiso)).scalars().all()) == 1
        assert len(db.execute(select(EnlaceRecuperacion)).scalars().all()) == 1
        evs = db.execute(select(EventoPendiente)).scalars().all()
        assert [e.nombre for e in evs] == ["usuario_creado"]
        bits = (
            db.execute(
                select(Bitacora).where(Bitacora.tabla == "usuario", Bitacora.accion == "crear")
            )
            .scalars()
            .all()
        )
        assert len(bits) == 1


def test_explain_indices_consulta_usuarios(app_usuarios, fabrica_sesion_pruebas):
    """Verifica con EXPLAIN que existen los índices (rol_id, estado) y (ultimo_ingreso)."""
    with fabrica_sesion_pruebas() as db:
        q_rol_estado = repositorio.consulta_usuarios(rol_id_filtro=1, estado="activo")
        sql_re = str(q_rol_estado.compile(db.bind, compile_kwargs={"literal_binds": True}))
        plan_re = db.execute(text(f"EXPLAIN {sql_re}")).mappings().all()
        assert any("rol_estado" in (f.get("possible_keys") or "") for f in plan_re)

        indices = db.execute(text("SHOW INDEX FROM usuario")).mappings().all()
        nombres = {idx["Key_name"] for idx in indices}
        assert "rol_estado" in nombres
        assert "ultimo_ingreso" in nombres


def test_validaciones_creacion_y_sin_actividad_excluye_recientes(
    app_usuarios, fabrica_sesion_pruebas
):
    c_admin = TestClient(app_usuarios)
    csrf_admin = _login(c_admin, "rgomez")

    base = {
        "usuario": "nuevo1",
        "nombre_completo": "Usuario Nuevo",
        "documento": "8001",
        "correo": "nuevo1@example.test",
        "rol": "nutricion",
        "acceso_desde": "2026-01-01",
        "motivo": "Ingreso válido",
    }

    # Motivo solo espacios -> 400
    r_mot = c_admin.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "prueba-val-motivo"},
        json={**base, "motivo": "   "},
    )
    assert r_mot.status_code == 400
    assert r_mot.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Documento con puntos -> 400
    r_doc = c_admin.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "prueba-val-doc"},
        json={**base, "documento": "123.456.789"},
    )
    assert r_doc.status_code == 400
    assert r_doc.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Usuario recién creado (ultimo_ingreso=None, creado_en=hoy) NO sale en sin_actividad=30
    r_ok = c_admin.post(
        "/usuarios",
        headers={"X-CSRF-Token": csrf_admin, "Idempotency-Key": "prueba-val-ok"},
        json=base,
    )
    assert r_ok.status_code == 201

    r_inact = c_admin.get("/usuarios", params={"sin_actividad": 30})
    assert r_inact.status_code == 200
    usuarios_inact = {u["usuario"] for u in r_inact.json()["elementos"]}
    assert "nuevo1" not in usuarios_inact
