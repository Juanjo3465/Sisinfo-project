"""Fixtures para las pruebas de `convenios` (P6)."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import COOKIE_CSRF, COOKIE_SESION, hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Sesion, Usuario
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.convenios.api import router
from sgda.modulos.parametros.modelos import Contrato, Franja, HorarioFranja

_PERMISOS = (
    ("convenios.cargar", False),
    ("convenios.editar", True),
    ("festivos.editar", True),
)


@pytest.fixture
def app_convenios(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    # Limpia el gancho D1 entre pruebas para evitar contaminación.
    monkeypatch.setattr(convenios_servicio, "_proveedor_uso_comidas", None)

    import sgda.modulos.acceso.servicio as acceso_servicio
    import sgda.modulos.auditoria.manejadores  # noqa: F401
    from sgda.core.seguridad import registrar_resolutor_sesion

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    with fabrica_sesion_pruebas() as db:
        r_doc = Rol(
            codigo="docencia",
            nombre="Docencia",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/docencia/convenios",
        )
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
        db.add_all([r_doc, r_hot, r_nut])
        db.flush()

        r_doc_lider = Rol(
            codigo="docencia_lider",
            nombre="Docencia · líder",
            rol_base_id=r_doc.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/docencia/convenios",
        )
        r_hot_lider = Rol(
            codigo="hoteleria_lider",
            nombre="Hotelería · líder",
            rol_base_id=r_hot.id,
            es_lider=True,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/hoteleria/periodo",
        )
        db.add_all([r_doc_lider, r_hot_lider])
        db.flush()

        permisos_por_codigo: dict[str, Permiso] = {}
        for codigo, solo_lider in _PERMISOS:
            p = Permiso(
                codigo=codigo,
                accion=codigo,
                reservado_lider=solo_lider,
                otorgable=False,
            )
            db.add(p)
            permisos_por_codigo[codigo] = p
        db.flush()

        db.add(RolPermiso(rol_id=r_doc.id, permiso_id=permisos_por_codigo["convenios.cargar"].id))
        db.add(
            RolPermiso(rol_id=r_doc_lider.id, permiso_id=permisos_por_codigo["convenios.cargar"].id)
        )
        db.add(
            RolPermiso(rol_id=r_doc_lider.id, permiso_id=permisos_por_codigo["convenios.editar"].id)
        )
        db.add(
            RolPermiso(rol_id=r_doc_lider.id, permiso_id=permisos_por_codigo["festivos.editar"].id)
        )

        clave = hash_contrasena("ClavePrueba#2026")
        ahora = ahora_utc().replace(tzinfo=None)
        hoy = date(2026, 1, 1)
        u_doc = Usuario(
            usuario="cmendez",
            nombre_completo="Carlos Méndez",
            documento="D-1006",
            correo="cmendez@homil.ejemplo",
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            acceso_desde=hoy,
            rol_id=r_doc.id,
            estado="activo",
            debe_cambiar_contrasena=False,
            creado_en=ahora,
        )
        u_doc_lider = Usuario(
            usuario="aramirez",
            nombre_completo="Andrea Ramírez",
            documento="D-1009",
            correo="aramirez@homil.ejemplo",
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            acceso_desde=hoy,
            rol_id=r_doc_lider.id,
            estado="activo",
            debe_cambiar_contrasena=False,
            creado_en=ahora,
        )
        u_hot = Usuario(
            usuario="lmartinez",
            nombre_completo="Luis Martínez",
            documento="D-1001",
            correo="lmartinez@homil.ejemplo",
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            acceso_desde=hoy,
            rol_id=r_hot.id,
            estado="activo",
            debe_cambiar_contrasena=False,
            creado_en=ahora,
        )
        u_nut = Usuario(
            usuario="mrojas",
            nombre_completo="Marta Rojas",
            documento="D-1003",
            correo="mrojas@homil.ejemplo",
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            acceso_desde=hoy,
            rol_id=r_nut.id,
            estado="activo",
            debe_cambiar_contrasena=False,
            creado_en=ahora,
        )
        db.add_all([u_doc, u_doc_lider, u_hot, u_nut])
        db.flush()

        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
                editado_por=u_doc_lider.id,
                editado_en=ahora,
            )
        )

        # Contrato y franjas de médicos mínimas para nombres en cupos/fechas especiales.
        contrato = Contrato(
            numero="CT-2026-P6",
            contratista="Contratista Demo",
            nombre="Contrato Alimentación P6",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2027, 12, 31),
            valor_total=1000000,
        )
        db.add(contrato)
        db.flush()

        franjas_ids: dict[str, int] = {}
        from datetime import time

        for orden, (nombre, desde_h, hasta_h) in enumerate(
            [
                ("Desayuno", time(6, 30), time(8, 30)),
                ("Almuerzo", time(11, 30), time(14, 0)),
                ("Cena", time(17, 30), time(19, 30)),
                ("Refrigerio", time(21, 0), time(22, 30)),
            ],
            start=1,
        ):
            f = Franja(
                contrato_id=contrato.id,
                nombre=nombre,
                tipo="normal",
                aplica_a="medicos" if nombre == "Refrigerio" else "ambos",
                orden=orden,
                activa=True,
            )
            db.add(f)
            db.flush()
            db.add(
                HorarioFranja(
                    franja_id=f.id,
                    desde=desde_h,
                    hasta=hasta_h,
                    vigente_desde=date(2026, 1, 1),
                    motivo="Semilla pruebas P6",
                    registrado_por=u_doc_lider.id,
                    registrado_en=ahora,
                )
            )
            franjas_ids[nombre] = f.id

        db.commit()
        ids = {
            "docencia": u_doc.id,
            "docencia_lider": u_doc_lider.id,
            "hoteleria": u_hot.id,
            "nutricion": u_nut.id,
            "franjas": franjas_ids,
        }

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def _sesion():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion
    return app, ids


def _cliente_autenticado(app, fabrica_sesion_pruebas, usuario_id: int) -> TestClient:
    token_sesion = secrets.token_urlsafe(24)
    token_csrf = secrets.token_urlsafe(24)
    ahora = ahora_utc().replace(tzinfo=None)
    with fabrica_sesion_pruebas() as db:
        db.add(
            Sesion(
                usuario_id=usuario_id,
                token_hash=hash_token(token_sesion),
                csrf_hash=hash_token(token_csrf),
                creada_en=ahora,
                ultima_actividad_en=ahora,
                vence_en=ahora + timedelta(hours=8),
                ip="127.0.0.1",
            )
        )
        db.commit()
    cliente = TestClient(app)
    cliente.cookies.set(COOKIE_SESION, token_sesion)
    cliente.cookies.set(COOKIE_CSRF, token_csrf)
    cliente.headers["X-CSRF-Token"] = token_csrf
    return cliente


@pytest.fixture
def cliente_docencia(app_convenios, fabrica_sesion_pruebas):
    app, ids = app_convenios
    return _cliente_autenticado(app, fabrica_sesion_pruebas, ids["docencia"])


@pytest.fixture
def cliente_docencia_lider(app_convenios, fabrica_sesion_pruebas):
    app, ids = app_convenios
    return _cliente_autenticado(app, fabrica_sesion_pruebas, ids["docencia_lider"])


@pytest.fixture
def cliente_hoteleria(app_convenios, fabrica_sesion_pruebas):
    app, ids = app_convenios
    return _cliente_autenticado(app, fabrica_sesion_pruebas, ids["hoteleria"])


@pytest.fixture
def cliente_nutricion(app_convenios, fabrica_sesion_pruebas):
    app, ids = app_convenios
    return _cliente_autenticado(app, fabrica_sesion_pruebas, ids["nutricion"])


def instante_utc_fijo(anio=2026, mes=6, dia=10, hora=15, minuto=0) -> datetime:
    return datetime(anio, mes, dia, hora, minuto, 0)
