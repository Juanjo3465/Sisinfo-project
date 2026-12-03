"""Pruebas de Mi cuenta y manejadores de correo [API 3], [API 17], [guía P1 T3]."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core import eventos
from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.eventos import Evento
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.correo import correo_servicio
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.auditoria.modelos import Bitacora


@pytest.fixture
def app_cuenta(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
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
            pantalla_inicio="/nutricion/programacion",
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
        db.add(
            Usuario(
                usuario="npardo",
                nombre_completo="Natalia Pardo",
                documento="5001",
                correo="npardo@example.test",
                telefono="3001112233",
                cargo="Nutricionista",
                dependencia="Nutrición clínica",
                rol_id=rol.id,
                estado="activo",
                acceso_desde=date(2020, 1, 1),
                contrasena_hash=clave,
                contrasena_cambiada_en=datetime(2026, 1, 1),
                debe_cambiar_contrasena=True,
                creado_en=datetime(2026, 1, 1),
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


def _login(cliente: TestClient, usuario: str = "npardo", clave: str = "ClaveInicial123") -> str:
    r = cliente.post("/auth/login", json={"usuario": usuario, "clave": clave})
    assert r.status_code == 200
    return cliente.cookies.get("sgda_csrf")


def test_obtener_y_editar_cuenta_con_version(app_cuenta, fabrica_sesion_pruebas):
    c = TestClient(app_cuenta)
    assert c.get("/cuenta").status_code == 401

    csrf = _login(c)
    r_get = c.get("/cuenta")
    assert r_get.status_code == 200
    datos = r_get.json()
    assert datos["nombre_completo"] == "Natalia Pardo"
    assert datos["documento"] == "5001"
    assert datos["dependencia"] == "Nutrición clínica"
    assert datos["rol"] == {"codigo": "nutricion", "nombre": "Nutrición"}
    assert datos["acceso_desde"] == "2020-01-01"
    assert datos["acceso_hasta"] is None
    v_actual = datos["version"]

    # Correo inválido o solo espacios -> 400
    for correo_malo in ("   ", "sin-arroba", "usuario@sindominio"):
        r_mal = c.patch(
            "/cuenta",
            headers={"X-CSRF-Token": csrf},
            json={
                "correo": correo_malo,
                "telefono": "3009998877",
                "cargo": "Nutricionista clínica",
                "version": v_actual,
            },
        )
        assert r_mal.status_code == 400
        assert r_mal.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Intentar editar campo no permitido (nombre_completo) -> 400
    r_extra = c.patch(
        "/cuenta",
        headers={"X-CSRF-Token": csrf},
        json={
            "correo": "nuevo@example.test",
            "telefono": "3009998877",
            "cargo": "Nutricionista clínica",
            "nombre_completo": "Otro",
            "version": v_actual,
        },
    )
    assert r_extra.status_code == 400
    assert r_extra.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS

    # Edición válida -> 200 y sube version
    r_patch = c.patch(
        "/cuenta",
        headers={"X-CSRF-Token": csrf},
        json={
            "correo": "nuevo@example.test",
            "telefono": "3009998877",
            "cargo": "Nutricionista clínica",
            "version": v_actual,
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["correo"] == "nuevo@example.test"
    assert r_patch.json()["version"] == v_actual + 1

    # Conflicto 409 con versión vieja
    r_conflicto = c.patch(
        "/cuenta",
        headers={"X-CSRF-Token": csrf},
        json={
            "correo": "otro@example.test",
            "telefono": None,
            "cargo": None,
            "version": v_actual,
        },
    )
    assert r_conflicto.status_code == 409
    assert r_conflicto.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE

    with fabrica_sesion_pruebas() as db:
        b = (
            db.execute(
                select(Bitacora).where(Bitacora.tabla == "usuario", Bitacora.accion == "modificar")
            )
            .scalars()
            .all()
        )
        assert len(b) == 1
        assert b[0].antes == {
            "correo": "npardo@example.test",
            "telefono": "3001112233",
            "cargo": "Nutricionista",
        }
        assert b[0].despues == {
            "correo": "nuevo@example.test",
            "telefono": "3009998877",
            "cargo": "Nutricionista clínica",
        }


def test_cambiar_contrasena_mantiene_actual_y_cierra_otras(app_cuenta):
    c1 = TestClient(app_cuenta)
    c2 = TestClient(app_cuenta)
    csrf1 = _login(c1)
    _login(c2)

    # Actual incorrecta -> 400
    r_mal = c1.patch(
        "/cuenta/contrasena",
        headers={"X-CSRF-Token": csrf1},
        json={"contrasena_actual": "Equivocada123", "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_mal.status_code == 400
    assert "contrasena_actual" in r_mal.json()["error"]["campos"]

    # Reutilizar la actual -> 409
    r_reuso = c1.patch(
        "/cuenta/contrasena",
        headers={"X-CSRF-Token": csrf1},
        json={"contrasena_actual": "ClaveInicial123", "contrasena_nueva": "ClaveInicial123"},
    )
    assert r_reuso.status_code == 409
    assert r_reuso.json()["error"]["codigo"] == Codigos.CONTRASENA_REUTILIZADA

    # Cambio válido -> 200, limpia debe_cambiar_contrasena, mantiene c1, cierra c2
    r_ok = c1.patch(
        "/cuenta/contrasena",
        headers={"X-CSRF-Token": csrf1},
        json={"contrasena_actual": "ClaveInicial123", "contrasena_nueva": "ClaveNuevaSegura1"},
    )
    assert r_ok.status_code == 200
    r_me1 = c1.get("/auth/me")
    assert r_me1.status_code == 200
    assert r_me1.json()["debe_cambiar_contrasena"] is False
    assert c2.get("/auth/me").status_code == 401


def test_manejadores_correo_recuperacion_y_bienvenida(app_cuenta, fabrica_sesion_pruebas):
    c = TestClient(app_cuenta)
    r_rec = c.post("/auth/recuperar-contrasena", json={"correo_o_usuario": "npardo"})
    assert r_rec.status_code == 202

    assert eventos.procesar_pendientes("prueba", limite=1) == 1

    with fabrica_sesion_pruebas() as db:
        u = db.execute(select(Usuario).where(Usuario.usuario == "npardo")).scalar_one()
        eventos.publicar(db, Evento.USUARIO_CREADO, {"usuario_id": u.id})
        db.commit()

    assert eventos.procesar_pendientes("prueba", limite=1) == 1

    assert len(correo_servicio.buzon_pruebas) == 2
    assert correo_servicio.buzon_pruebas[0].destinatario == "npardo@example.test"
    assert "/restablecer-contrasena?token=" in correo_servicio.buzon_pruebas[0].cuerpo
    assert correo_servicio.buzon_pruebas[1].asunto == "SGDA · Creación de usuario"
    assert "/restablecer-contrasena?token=" in correo_servicio.buzon_pruebas[1].cuerpo
