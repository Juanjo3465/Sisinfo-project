"""Pruebas de recuperación y restablecimiento de contraseña [API 3], [guía P1 T2]."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core import eventos
from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.modelos import EventoPendiente, ParametroSistema
from sgda.core.seguridad import hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.correo import correo_servicio
from sgda.modulos.acceso.modelos import (
    ContrasenaAnterior,
    EnlaceRecuperacion,
    Rol,
    Sesion,
    Usuario,
)
from sgda.modulos.auditoria.modelos import Bitacora


@pytest.fixture
def app_recuperacion(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.eventos.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.acceso.manejadores  # noqa: F401 - registra manejadores de correo
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitacora

    correo_servicio.limpiar_buzon()
    clave = hash_contrasena("ClaveInicial123")
    with fabrica_sesion_pruebas() as db:
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(rol)
        db.flush()
        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
            )
        )
        db.add_all(
            [
                Usuario(
                    usuario="npardo",
                    nombre_completo="Natalia Pardo",
                    documento="4001",
                    correo="npardo@example.test",
                    rol_id=rol.id,
                    estado="activo",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=datetime(2026, 1, 1),
                    debe_cambiar_contrasena=True,
                    creado_en=datetime(2026, 1, 1),
                    version=1,
                ),
                Usuario(
                    usuario="inactiva",
                    nombre_completo="Cuenta Inactiva",
                    documento="4002",
                    correo="inactiva@example.test",
                    rol_id=rol.id,
                    estado="desactivado",
                    acceso_desde=date(2020, 1, 1),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=datetime(2026, 1, 1),
                    debe_cambiar_contrasena=False,
                    creado_en=datetime(2026, 1, 1),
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


def test_recuperar_sin_enumeracion(app_recuperacion, fabrica_sesion_pruebas):
    c = TestClient(app_recuperacion)
    esperado = "Si la cuenta existe, enviamos un enlace al correo registrado."

    r_inexistente = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "nadie"})
    assert r_inexistente.status_code == 202
    assert r_inexistente.json()["mensaje"] == esperado

    r_inactiva = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "inactiva"})
    assert r_inactiva.status_code == 202
    assert r_inactiva.json()["mensaje"] == esperado

    with fabrica_sesion_pruebas() as db:
        assert db.execute(select(EnlaceRecuperacion)).scalars().all() == []
        assert db.execute(select(EventoPendiente)).scalars().all() == []


def test_recuperar_y_restablecer_flujo_completo(app_recuperacion, fabrica_sesion_pruebas):
    c_sesion = TestClient(app_recuperacion)
    assert (
        c_sesion.post(
            "/auth/login", json={"usuario": "npardo", "clave": "ClaveInicial123"}
        ).status_code
        == 200
    )
    assert c_sesion.get("/auth/me").status_code == 200

    c_pub = TestClient(app_recuperacion)
    r_rec = c_pub.post(
        "/auth/recuperar-contrasena", json={"correo_o_usuario": "npardo@example.test"}
    )
    assert r_rec.status_code == 202

    with fabrica_sesion_pruebas() as db:
        assert db.execute(select(EnlaceRecuperacion)).scalars().all() == []
        eventos_bd = db.execute(select(EventoPendiente)).scalars().all()
        assert len(eventos_bd) == 1
        assert eventos_bd[0].nombre == "contrasena_solicitada"
        assert eventos_bd[0].datos["es_temporal"] is False

    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    assert len(correo_servicio.buzon_pruebas) == 1
    cuerpo = correo_servicio.buzon_pruebas[0].cuerpo
    token_plano = cuerpo.split("/restablecer-contrasena?token=")[1].splitlines()[0].strip()

    with fabrica_sesion_pruebas() as db:
        enlaces = db.execute(select(EnlaceRecuperacion)).scalars().all()
        assert len(enlaces) == 1
        enlace = enlaces[0]
        assert enlace.usado_en is None
        assert enlace.vence_en - enlace.creado_en == timedelta(minutes=30)

    # Contraseña débil -> 400
    r_debil = c_pub.post(
        "/auth/restablecer-contrasena",
        json={"token": token_plano, "contrasena_nueva": "corta"},
    )
    assert r_debil.status_code == 400
    assert r_debil.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Reutilizar la actual -> 409 contrasena_reutilizada
    r_reuso = c_pub.post(
        "/auth/restablecer-contrasena",
        json={"token": token_plano, "contrasena_nueva": "ClaveInicial123"},
    )
    assert r_reuso.status_code == 409
    assert r_reuso.json()["error"]["codigo"] == Codigos.CONTRASENA_REUTILIZADA

    # Restablecimiento válido -> 200, cierra sesiones previas, marca enlace usado
    r_ok = c_pub.post(
        "/auth/restablecer-contrasena",
        json={"token": token_plano, "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json() == {"ok": True}

    # La sesión abierta previamente quedó cerrada
    assert c_sesion.get("/auth/me").status_code == 401

    # Segundo uso del mismo token -> 409 enlace_vencido
    r_segundo = c_pub.post(
        "/auth/restablecer-contrasena",
        json={"token": token_plano, "contrasena_nueva": "ClaveOtraSegura2"},
    )
    assert r_segundo.status_code == 409
    assert r_segundo.json()["error"]["codigo"] == Codigos.ENLACE_VENCIDO

    # Ingreso con la nueva contraseña funciona y debe_cambiar_contrasena = False
    r_login = c_pub.post("/auth/login", json={"usuario": "npardo", "clave": "ClaveNuevaSegura1"})
    assert r_login.status_code == 200
    assert r_login.json()["debe_cambiar_contrasena"] is False

    with fabrica_sesion_pruebas() as db:
        anteriores = db.execute(select(ContrasenaAnterior)).scalars().all()
        assert len(anteriores) == 1
        sesiones = db.execute(select(Sesion)).scalars().all()
        assert len(sesiones) == 1  # solo la del último login
        bitacoras = (
            db.execute(
                select(Bitacora).where(Bitacora.tabla == "usuario", Bitacora.accion == "modificar")
            )
            .scalars()
            .all()
        )
        assert len(bitacoras) == 1


def test_restablecer_token_vencido_o_inexistente(app_recuperacion, fabrica_sesion_pruebas):
    c = TestClient(app_recuperacion)
    r_inv = c.post(
        "/auth/restablecer-contrasena",
        json={"token": "no-existe", "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_inv.status_code == 409
    assert r_inv.json()["error"]["codigo"] == Codigos.ENLACE_VENCIDO

    with fabrica_sesion_pruebas() as db:
        u = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()
        ahora = datetime(2020, 1, 1)
        db.add(
            EnlaceRecuperacion(
                usuario_id=u.id,
                token_hash=hash_token("token-vencido"),
                creado_en=ahora,
                vence_en=ahora + timedelta(minutes=30),
                usado_en=None,
            )
        )
        db.commit()

    r_exp = c.post(
        "/auth/restablecer-contrasena",
        json={"token": "token-vencido", "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_exp.status_code == 409
    assert r_exp.json()["error"]["codigo"] == Codigos.ENLACE_VENCIDO


def test_restablecer_rechaza_ultimas_5_contrasenas(app_recuperacion, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        u = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()
        base = datetime(2026, 2, 1)
        for i in range(1, 5):
            db.add(
                ContrasenaAnterior(
                    usuario_id=u.id,
                    contrasena_hash=hash_contrasena(f"ClaveVieja{i}00"),
                    usada_hasta=base + timedelta(days=i),
                )
            )
        ahora = ahora_utc().replace(tzinfo=None)
        db.add(
            EnlaceRecuperacion(
                usuario_id=u.id,
                token_hash=hash_token("token-valido-5"),
                creado_en=ahora,
                vence_en=ahora + timedelta(minutes=30),
                usado_en=None,
            )
        )
        db.commit()

    c = TestClient(app_recuperacion)
    r = c.post(
        "/auth/restablecer-contrasena",
        json={"token": "token-valido-5", "contrasena_nueva": "ClaveVieja200"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.CONTRASENA_REUTILIZADA


def _extraer_token(indice_correo: int) -> str:
    cuerpo = correo_servicio.buzon_pruebas[indice_correo].cuerpo
    return cuerpo.split("/restablecer-contrasena?token=")[1].splitlines()[0].strip()


def test_invalidacion_enlaces_previos_y_cambio_propio(app_recuperacion, fabrica_sesion_pruebas):
    c = TestClient(app_recuperacion)

    # Cadena vacía / solo espacios -> 400
    r_vacio = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "   "})
    assert r_vacio.status_code == 400

    # 1. Primera solicitud -> token_1
    r1 = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "npardo"})
    assert r1.status_code == 202
    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    token_1 = _extraer_token(0)

    # 2. Segunda solicitud -> invalida token_1 y emite token_2
    r2 = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "npardo"})
    assert r2.status_code == 202
    assert eventos.procesar_pendientes("prueba", limite=1) == 1
    token_2 = _extraer_token(1)
    assert token_1 != token_2

    r_viejo = c.post(
        "/auth/restablecer-contrasena",
        json={"token": token_1, "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_viejo.status_code == 409
    assert r_viejo.json()["error"]["codigo"] == Codigos.ENLACE_VENCIDO

    # 3. Cambiar contraseña propia también invalida token_2
    assert (
        c.post("/auth/login", json={"usuario": "npardo", "clave": "ClaveInicial123"}).status_code
        == 200
    )
    csrf = c.cookies.get("sgda_csrf")
    r_cambio = c.patch(
        "/cuenta/contrasena",
        headers={"X-CSRF-Token": csrf},
        json={"contrasena_actual": "ClaveInicial123", "contrasena_nueva": "ClavePropiaSegura1"},
    )
    assert r_cambio.status_code == 200

    r_token_2 = c.post(
        "/auth/restablecer-contrasena",
        json={"token": token_2, "contrasena_nueva": "ClaveOtraSegura2"},
    )
    assert r_token_2.status_code == 409
    assert r_token_2.json()["error"]["codigo"] == Codigos.ENLACE_VENCIDO
