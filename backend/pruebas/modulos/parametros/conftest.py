"""Fixtures de las pruebas de `parametros` (T1–T6) [guía P2].

Monta una app con el router de `parametros`, siembra lo mínimo de `acceso` (roles,
permisos, usuarios de hotelería líder y Nutrición líder) y expone un cliente que
inicia sesión directamente en la base (sin pasar por `/auth/login`, que es de P1),
igual que la ayuda `sesion_de` que describe la guía B1 T9.
"""

from __future__ import annotations

import secrets
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import COOKIE_CSRF, COOKIE_SESION, hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import (
    Permiso,
    Rol,
    RolPermiso,
    Sesion,
    Usuario,
)
from sgda.modulos.parametros.api import router

# Permisos que P2 usa [guía P2 §5]; se siembran para asignarlos a sus roles líder.
_PERMISOS = (
    ("parametros.editar", True),
    ("franjas.reglas_editar", True),
    ("configuracion.editar_nutricion", True),
)

# Parámetros de sistema que P2 lee (de B1); se siembran para las pruebas.
_PARAMETROS = (
    ("periodo_duracion_predeterminada", "mensual", "texto", "configuracion.editar_hoteleria"),
    ("sesion_inactividad_min", "10", "entero", "configuracion.editar_sesion"),
)


@pytest.fixture
def app_parametros(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.acceso.servicio as acceso_servicio  # registra el resolutor de sesión
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitácora
    from sgda.core.seguridad import registrar_resolutor_sesion

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    with fabrica_sesion_pruebas() as db:
        # Roles: hotelería (base + líder), Nutrición (base + líder), admin.
        r_hot = Rol(
            codigo="hoteleria",
            nombre="Hotelería",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/hoteleria/periodo",
        )
        r_nut = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        r_doc = Rol(
            codigo="docencia",
            nombre="Docencia",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/docencia/convenios",
        )
        r_con = Rol(
            codigo="contratista",
            nombre="Contratista",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/contratista/inicio",
        )
        db.add_all([r_hot, r_nut, r_doc, r_con])
        db.flush()
        r_hot_lider = Rol(
            codigo="hoteleria_lider",
            nombre="Hotelería · líder",
            rol_base_id=r_hot.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/hoteleria/periodo",
        )
        r_nut_lider = Rol(
            codigo="nutricion_lider",
            nombre="Nutrición · líder",
            rol_base_id=r_nut.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add_all([r_hot_lider, r_nut_lider])
        db.flush()

        permisos: dict[str, Permiso] = {}
        for codigo, reservado in _PERMISOS:
            p = Permiso(codigo=codigo, accion=codigo, reservado_lider=reservado, otorgable=False)
            db.add(p)
            permisos[codigo] = p
        db.flush()
        db.add_all(
            [
                RolPermiso(rol_id=r_hot_lider.id, permiso_id=permisos["parametros.editar"].id),
                RolPermiso(rol_id=r_nut_lider.id, permiso_id=permisos["franjas.reglas_editar"].id),
                RolPermiso(
                    rol_id=r_nut_lider.id,
                    permiso_id=permisos["configuracion.editar_nutricion"].id,
                ),
            ]
        )
        for clave, valor, tipo, permiso_edicion in _PARAMETROS:
            db.add(
                ParametroSistema(
                    clave=clave, valor=valor, tipo=tipo, permiso_edicion=permiso_edicion
                )
            )

        ahora = ahora_utc().replace(tzinfo=None)
        usuarios = {
            "hoteleria": r_hot.id,
            "hoteleria_lider": r_hot_lider.id,
            "nutricion": r_nut.id,
            "nutricion_lider": r_nut_lider.id,
            "docencia": r_doc.id,
            "contratista": r_con.id,
        }
        for i, (nombre_rol, rol_id) in enumerate(usuarios.items(), start=1):
            db.add(
                Usuario(
                    usuario=nombre_rol,
                    nombre_completo=nombre_rol.title(),
                    documento=f"P2-{i:03d}",
                    correo=f"{nombre_rol}@demo.test",
                    rol_id=rol_id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=hash_contrasena("ClaveP2Pruebas"),
                    contrasena_cambiada_en=ahora,
                    debe_cambiar_contrasena=False,
                    creado_en=ahora,
                    version=1,
                )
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


@pytest.fixture
def cliente(app_parametros):
    return TestClient(app_parametros)


def iniciar_sesion(cliente: TestClient, fabrica_sesion, usuario: str) -> str:
    """Crea una sesión en la base para `usuario`, pone las cookies en el cliente y
    devuelve el valor CSRF (para el encabezado X-CSRF-Token en POST/PATCH)."""
    valor_sesion = secrets.token_urlsafe(32)
    valor_csrf = secrets.token_urlsafe(32)
    ahora = ahora_utc().replace(tzinfo=None)
    with fabrica_sesion() as db:
        u = db.execute(
            __import__("sqlalchemy").select(Usuario).filter_by(usuario=usuario)
        ).scalar_one()
        db.add(
            Sesion(
                token_hash=hash_token(valor_sesion),
                csrf_hash=hash_token(valor_csrf),
                usuario_id=u.id,
                creada_en=ahora,
                ultima_actividad_en=ahora,
                vence_en=ahora + timedelta(hours=12),
                ip="127.0.0.1",
            )
        )
        db.commit()
    cliente.cookies.set(COOKIE_SESION, valor_sesion)
    cliente.cookies.set(COOKIE_CSRF, valor_csrf)
    return valor_csrf
