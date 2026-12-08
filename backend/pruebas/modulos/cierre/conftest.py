"""Fixtures de integración de `cierre` (P9). Contra MySQL 8 en Docker."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Usuario
from sgda.modulos.cierre.api import router
from sgda.modulos.parametros.modelos import Contrato, Franja, Periodo

# (código permiso, reservado al líder)
_PERMISOS = (
    ("periodos.cerrar", True),
    ("periodos.aprobar", True),
    ("novedades.resolver", True),
    ("ajustes.registrar", True),
    ("novedades.cerrar_muchas_peticiones", False),
)

_ROLES = (
    ("hoteleria", "Hotelería", "/hoteleria/periodo"),
    ("nutricion", "Nutrición", "/nutricion/programacion"),
    ("enfermeria", "Enfermería", "/enfermeria/censo"),
    ("docencia", "Docencia", "/docencia/convenios"),
    ("contratista", "Contratista", "/contratista/envios"),
    ("admin_ti", "Administración TI", "/ti/inicio"),
)

# Qué permisos recibe cada rol en las pruebas.
_PERMISOS_POR_ROL = {
    "hoteleria": [
        "periodos.cerrar",
        "periodos.aprobar",
        "novedades.resolver",
        "ajustes.registrar",
    ],
    "nutricion": ["novedades.cerrar_muchas_peticiones"],
    "enfermeria": ["novedades.cerrar_muchas_peticiones"],
}


@pytest.fixture
def app_cierre(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.cierre.servicio.FabricaSesion", fabrica_sesion_pruebas)

    import sgda.modulos.acceso.servicio as acceso_servicio
    import sgda.modulos.auditoria.manejadores  # noqa: F401
    from sgda.core.seguridad import registrar_resolutor_sesion

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    ids: dict = {}
    with fabrica_sesion_pruebas() as db:
        roles: dict[str, Rol] = {}
        for codigo, nombre, inicio in _ROLES:
            r = Rol(
                codigo=codigo,
                nombre=nombre,
                es_lider=False,
                descripcion="-",
                alcance="-",
                pantalla_inicio=inicio,
            )
            db.add(r)
            roles[codigo] = r
        db.flush()
        # Cada rol es su propia familia base (como las semillas): rol_base_id = su id.
        for r in roles.values():
            r.rol_base_id = r.id
        db.flush()

        permisos: dict[str, Permiso] = {}
        for codigo, solo_lider in _PERMISOS:
            p = Permiso(codigo=codigo, accion=codigo, reservado_lider=solo_lider, otorgable=False)
            db.add(p)
            permisos[codigo] = p
        db.flush()

        for rol_codigo, codigos in _PERMISOS_POR_ROL.items():
            for c in codigos:
                db.add(RolPermiso(rol_id=roles[rol_codigo].id, permiso_id=permisos[c].id))

        clave = hash_contrasena("ClavePrueba#2026")
        ahora = ahora_utc().replace(tzinfo=None)
        hoy = date(2026, 1, 1)
        usuarios: dict[str, int] = {}
        for i, (codigo, _nombre, _inicio) in enumerate(_ROLES, start=1):
            u = Usuario(
                usuario=f"u_{codigo}",
                nombre_completo=f"Usuario {codigo}",
                documento=f"D-{2000 + i}",
                correo=f"{codigo}@homil.ejemplo",
                contrasena_hash=clave,
                contrasena_cambiada_en=ahora,
                acceso_desde=hoy,
                rol_id=roles[codigo].id,
                estado="activo",
                debe_cambiar_contrasena=False,
                creado_en=ahora,
            )
            db.add(u)
            db.flush()
            usuarios[codigo] = u.id

        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
                editado_por=usuarios["hoteleria"],
                editado_en=ahora,
            )
        )

        contrato = Contrato(
            numero="CT-2026-P9",
            contratista="Contratista Demo",
            nombre="Contrato P9",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2027, 12, 31),
            valor_total=Decimal("1000000.00"),
            version=1,
        )
        db.add(contrato)
        db.flush()

        franja = Franja(
            contrato_id=contrato.id,
            nombre="Almuerzo",
            tipo="normal",
            aplica_a="pacientes",
            orden=1,
            activa=True,
            version=1,
        )
        db.add(franja)
        db.flush()

        p_abierto = Periodo(
            contrato_id=contrato.id,
            nombre="Noviembre 2026",
            tipo="mensual",
            desde=date(2026, 11, 1),
            hasta=date(2026, 11, 30),
            estado="abierto",
            version=1,
        )
        p_revision = Periodo(
            contrato_id=contrato.id,
            nombre="Octubre 2026",
            tipo="mensual",
            desde=date(2026, 10, 1),
            hasta=date(2026, 10, 31),
            estado="en_revision",
            version=1,
        )
        db.add_all([p_abierto, p_revision])
        db.flush()

        ids = {
            "usuarios": usuarios,
            "contrato_id": contrato.id,
            "periodo_abierto": p_abierto.id,
            "periodo_revision": p_revision.id,
            "franja_id": franja.id,
        }
        db.commit()

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def _sesion_pruebas():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion_pruebas
    return app, ids, fabrica_sesion_pruebas


@pytest.fixture
def cliente(app_cierre):
    app, _ids, _fabrica = app_cierre
    return TestClient(app)
