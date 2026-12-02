"""Pruebas unitarias de `acceso.dominio` y regresión S-38/S-39/vigencia [guía P1 T1]."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, DatosInvalidos, registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.modulos.acceso import dominio
from sgda.modulos.acceso.api import router
from sgda.modulos.acceso.dominio import (
    ContrasenaReutilizada,
    CuentaDesactivada,
    errores_politica_contrasena,
    esta_en_vigencia,
    exigir_vigencia,
    validar_permisos_extra,
    validar_politica_contrasena,
    verificar_no_reutilizada,
)
from sgda.modulos.acceso.modelos import Permiso, Rol, Usuario


@dataclass
class _UsuarioFake:
    estado: str
    acceso_desde: date
    acceso_hasta: date | None = None


@dataclass
class _RolFake:
    codigo: str


@dataclass
class _PermisoFake:
    codigo: str
    otorgable: bool
    rol_base_permitido: str | None = None


# --- Pruebas unitarias puras de dominio.py -----------------------------------


def test_politica_contrasena_valida():
    assert errores_politica_contrasena("ClaveSegura12") == []
    validar_politica_contrasena("ClaveSegura12")


@pytest.mark.parametrize(
    ("clave", "fragmento"),
    [
        ("Corta1A", "al menos 12 caracteres"),
        ("todominuscula12", "al menos una letra mayúscula"),
        ("TODOMAYUSCULA12", "al menos una letra minúscula"),
        ("SinNumerosValida", "al menos un número"),
    ],
)
def test_politica_contrasena_rechaza_requisito(clave: str, fragmento: str):
    faltantes = errores_politica_contrasena(clave)
    assert fragmento in faltantes
    with pytest.raises(DatosInvalidos) as exc:
        validar_politica_contrasena(clave)
    assert exc.value.http == 400
    assert exc.value.codigo == Codigos.DATOS_INVALIDOS
    assert "contrasena_nueva" in exc.value.campos


def test_politica_contrasena_lista_todos_los_faltantes():
    faltantes = errores_politica_contrasena("abc")
    assert len(faltantes) == 3  # longitud, mayúscula, número


def test_verificar_no_reutilizada_ultimas_5():
    hashes = [hash_contrasena(f"ClaveAnterior{i}") for i in range(1, 6)]
    # Una clave nueva pasa
    verificar_no_reutilizada("ClaveTotalNueva99", hashes)
    # Cualquiera de las últimas 5 falla con 409 contrasena_reutilizada
    with pytest.raises(ContrasenaReutilizada) as exc:
        verificar_no_reutilizada("ClaveAnterior3", hashes)
    assert exc.value.http == 409
    assert exc.value.codigo == Codigos.CONTRASENA_REUTILIZADA
    # Una 6ta más vieja ya no bloquea
    hashes_con_sexta = hashes + [hash_contrasena("ClaveMuyVieja6")]
    verificar_no_reutilizada("ClaveMuyVieja6", hashes_con_sexta)


def test_esta_en_vigencia_y_exigir_vigencia():
    hoy = date(2026, 6, 15)
    assert esta_en_vigencia(_UsuarioFake("activo", date(2026, 1, 1), None), hoy)
    assert esta_en_vigencia(_UsuarioFake("activo", hoy, hoy), hoy)
    assert not esta_en_vigencia(_UsuarioFake("desactivado", date(2026, 1, 1), None), hoy)
    assert not esta_en_vigencia(_UsuarioFake("activo", hoy + timedelta(days=1), None), hoy)
    assert not esta_en_vigencia(
        _UsuarioFake("activo", date(2026, 1, 1), hoy - timedelta(days=1)), hoy
    )

    with pytest.raises(CuentaDesactivada) as exc:
        exigir_vigencia(_UsuarioFake("activo", date(2026, 1, 1), hoy - timedelta(days=1)), hoy)
    assert exc.value.http == 403
    assert exc.value.codigo == Codigos.CUENTA_DESACTIVADA


def test_validar_permisos_extra():
    catalogo = [
        _PermisoFake("dietas.cancelar", otorgable=True, rol_base_permitido="nutricion"),
        _PermisoFake("dietas.consultar", otorgable=False, rol_base_permitido=None),
    ]
    # Rol general nutricion y su líder pueden recibir dietas.cancelar
    res = validar_permisos_extra(
        _RolFake("nutricion"), ["dietas.cancelar", "dietas.cancelar"], catalogo
    )
    assert [p.codigo for p in res] == ["dietas.cancelar"]

    res_lider = validar_permisos_extra(
        _RolFake("nutricion_lider"), ["dietas.cancelar"], catalogo, codigo_base="nutricion"
    )
    assert [p.codigo for p in res_lider] == ["dietas.cancelar"]

    # Otro rol -> 400
    with pytest.raises(DatosInvalidos):
        validar_permisos_extra(_RolFake("enfermeria"), ["dietas.cancelar"], catalogo)

    # Permiso no otorgable -> 400
    with pytest.raises(DatosInvalidos):
        validar_permisos_extra(_RolFake("nutricion"), ["dietas.consultar"], catalogo)

    # Permiso inexistente -> 400
    with pytest.raises(DatosInvalidos):
        validar_permisos_extra(_RolFake("nutricion"), ["inexistente"], catalogo)


# --- Pruebas de integración MySQL: S-38, S-39 y vigencia en /auth/login ------


@pytest.fixture
def app_acceso(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    clave = hash_contrasena("ClaveValida123")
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
            Permiso(
                codigo="dietas.consultar",
                accion="Consultar",
                reservado_lider=False,
                otorgable=False,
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
        hoy = date.today()
        db.add_all(
            [
                Usuario(
                    usuario="vigente",
                    nombre_completo="Usuario Vigente",
                    documento="3001",
                    correo="vigente@example.test",
                    rol_id=rol.id,
                    estado="activo",
                    acceso_desde=hoy - timedelta(days=10),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=datetime(2026, 1, 1),
                    debe_cambiar_contrasena=False,
                    creado_en=datetime(2026, 1, 1),
                    version=1,
                ),
                Usuario(
                    usuario="futuro",
                    nombre_completo="Usuario Futuro",
                    documento="3002",
                    correo="futuro@example.test",
                    rol_id=rol.id,
                    estado="activo",
                    acceso_desde=hoy + timedelta(days=2),
                    contrasena_hash=clave,
                    contrasena_cambiada_en=datetime(2026, 1, 1),
                    debe_cambiar_contrasena=False,
                    creado_en=datetime(2026, 1, 1),
                    version=1,
                ),
                Usuario(
                    usuario="vencido",
                    nombre_completo="Usuario Vencido",
                    documento="3003",
                    correo="vencido@example.test",
                    rol_id=rol.id,
                    estado="activo",
                    acceso_desde=hoy - timedelta(days=30),
                    acceso_hasta=hoy - timedelta(days=1),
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


def test_s38_sin_bloqueo_por_cuenta(app_acceso):
    assert dominio.BLOQUEO_POR_CUENTA is False
    c = TestClient(app_acceso)
    for _ in range(12):
        r = c.post("/auth/login", json={"usuario": "vigente", "clave": "incorrecta"})
        assert r.status_code == 401
        assert r.json()["error"]["codigo"] == Codigos.CREDENCIALES_INVALIDAS
    # La cuenta no se bloquea: un ingreso correcto sigue funcionando
    r_ok = c.post("/auth/login", json={"usuario": "vigente", "clave": "ClaveValida123"})
    assert r_ok.status_code == 200


def test_s39_sesiones_concurrentes(app_acceso):
    assert dominio.SESIONES_CONCURRENTES is True
    c1 = TestClient(app_acceso)
    c2 = TestClient(app_acceso)
    assert (
        c1.post("/auth/login", json={"usuario": "vigente", "clave": "ClaveValida123"}).status_code
        == 200
    )
    assert (
        c2.post("/auth/login", json={"usuario": "vigente", "clave": "ClaveValida123"}).status_code
        == 200
    )
    # Ambas sesiones están activas al tiempo
    assert c1.get("/auth/me").status_code == 200
    assert c2.get("/auth/me").status_code == 200
    # Cerrar c1 no invalida c2
    csrf1 = c1.cookies.get("sgda_csrf")
    assert c1.post("/auth/logout", headers={"X-CSRF-Token": csrf1}).status_code == 200
    assert c1.get("/auth/me").status_code == 401
    assert c2.get("/auth/me").status_code == 200


def test_login_rechaza_fuera_de_vigencia(app_acceso):
    c = TestClient(app_acceso)
    for usuario in ("futuro", "vencido"):
        r = c.post("/auth/login", json={"usuario": usuario, "clave": "ClaveValida123"})
        assert r.status_code == 403
        assert r.json()["error"]["codigo"] == Codigos.CUENTA_DESACTIVADA
