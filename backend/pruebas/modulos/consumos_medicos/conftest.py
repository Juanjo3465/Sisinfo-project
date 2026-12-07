"""Fixtures para las pruebas de integración de `consumos_medicos` (P7)."""

from __future__ import annotations

import secrets
from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import COOKIE_CSRF, COOKIE_SESION, hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Sesion, Usuario
from sgda.modulos.consumos_medicos.api import router
from sgda.modulos.convenios.modelos import (
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
    ServicioMedico,
)
from sgda.modulos.parametros.modelos import (
    Contrato,
    Franja,
    HorarioFranja,
    MenuDieta,
    MenuFranja,
    Periodo,
)

_PERMISOS = (
    ("comidas_medicos.registrar", False),
    ("cargas.biometrico", False),
    ("cargas.consultar", False),
    ("convenios.cargar", False),
)


@pytest.fixture
def app_consumos_medicos(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)

    import sgda.modulos.acceso.servicio as acceso_servicio
    import sgda.modulos.auditoria.manejadores  # noqa: F401
    from sgda.core.seguridad import registrar_resolutor_sesion

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    with fabrica_sesion_pruebas() as db:
        r_hot = Rol(
            codigo="hoteleria",
            nombre="Hotelería",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/hoteleria/periodo",
        )
        r_doc = Rol(
            codigo="docencia",
            nombre="Docencia",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/docencia/convenios",
        )
        r_nut = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add_all([r_hot, r_doc, r_nut])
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

        db.add_all(
            [
                RolPermiso(
                    rol_id=r_hot.id,
                    permiso_id=permisos_por_codigo["comidas_medicos.registrar"].id,
                ),
                RolPermiso(
                    rol_id=r_hot.id,
                    permiso_id=permisos_por_codigo["cargas.biometrico"].id,
                ),
                RolPermiso(
                    rol_id=r_hot.id,
                    permiso_id=permisos_por_codigo["cargas.consultar"].id,
                ),
                RolPermiso(
                    rol_id=r_doc.id,
                    permiso_id=permisos_por_codigo["convenios.cargar"].id,
                ),
            ]
        )

        clave = hash_contrasena("ClavePrueba#2026")
        ahora = ahora_utc().replace(tzinfo=None)
        hoy = date(2026, 1, 1)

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
        u_hot2 = Usuario(
            usuario="sgarcia",
            nombre_completo="Sofía García",
            documento="D-1002",
            correo="sgarcia@homil.ejemplo",
            contrasena_hash=clave,
            contrasena_cambiada_en=ahora,
            acceso_desde=hoy,
            rol_id=r_hot.id,
            estado="activo",
            debe_cambiar_contrasena=False,
            creado_en=ahora,
        )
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
        db.add_all([u_hot, u_hot2, u_doc, u_nut])
        db.flush()

        db.add(
            ParametroSistema(
                clave="sesion_inactividad_min",
                valor="10",
                tipo="entero",
                permiso_edicion="configuracion.editar_sesion",
                editado_por=u_hot.id,
                editado_en=ahora,
            )
        )

        contrato = Contrato(
            numero="CT-2026-P7",
            contratista="Contratista Demo",
            nombre="Contrato Alimentación P7",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2027, 12, 31),
            valor_total=Decimal("1000000.00"),
            version=1,
        )
        db.add(contrato)
        db.flush()

        periodo_dic = Periodo(
            contrato_id=contrato.id,
            nombre="Diciembre 2026",
            tipo="mensual",
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            estado="abierto",
            version=1,
        )
        db.add(periodo_dic)
        db.flush()

        franjas_ids: dict[str, int] = {}
        for orden, (nombre, desde_h, hasta_h, aplica_a) in enumerate(
            [
                ("Desayuno", time(6, 0), time(8, 30), "medicos"),
                ("Almuerzo", time(12, 0), time(14, 30), "medicos"),
                ("Comida", time(17, 30), time(19, 30), "medicos"),
                ("Refrigerio", time(20, 0), time(21, 0), "medicos"),
                ("Onces", time(15, 0), time(15, 30), "pacientes"),
            ],
            start=1,
        ):
            f = Franja(
                contrato_id=contrato.id,
                nombre=nombre,
                tipo="normal",
                aplica_a=aplica_a,
                orden=orden,
                activa=True,
                version=1,
            )
            db.add(f)
            db.flush()
            db.add(
                HorarioFranja(
                    franja_id=f.id,
                    desde=desde_h,
                    hasta=hasta_h,
                    vigente_desde=date(2026, 1, 1),
                    motivo="Semilla P7",
                    registrado_por=u_hot.id,
                    registrado_en=ahora,
                )
            )
            franjas_ids[nombre] = f.id

        menus_ids: dict[str, int] = {}
        for nombre, codigo, categoria, franja_nombre in [
            ("Desayuno de médicos", "DM", "menu_medico", "Desayuno"),
            ("Almuerzo de médicos", "AM", "menu_medico", "Almuerzo"),
            ("Almuerzo de médicos vegetariano", "AMV", "menu_medico", "Almuerzo"),
            ("Comida de médicos", "CM", "menu_medico", "Comida"),
            ("Comida de médicos vegetariano", "CMV", "menu_medico", "Comida"),
            ("Refrigerio de médicos", "RM", "menu_medico", "Refrigerio"),
            ("Dieta Normal", "DN", "dieta", "Onces"),
            ("Gelatina sin azúcar", "GEL", "adicional", None),
        ]:
            item = MenuDieta(
                contrato_id=contrato.id,
                categoria=categoria,
                nombre=nombre,
                codigo=codigo,
                sin_servicio=False,
                disponible_desde=date(2026, 1, 1),
                disponible_hasta=None,
                motivo="Semilla P7",
                version=1,
            )
            db.add(item)
            db.flush()
            if franja_nombre is not None:
                db.add(MenuFranja(menu_dieta_id=item.id, franja_id=franjas_ids[franja_nombre]))
            menus_ids[codigo] = item.id

        srv = ServicioMedico(nombre="MEDICINA INTERNA")
        db.add(srv)
        db.flush()

        m1 = Medico(documento="0010987654", nombre_completo="CARLOS ALBERTO GÓMEZ")
        m2 = Medico(documento="1020304050", nombre_completo="LAURA PATRICIA DÍAZ")
        m3 = Medico(documento="9988776655", nombre_completo="ANDRÉS FELIPE TORRES")
        db.add_all([m1, m2, m3])
        db.flush()

        c1 = Convenio(
            medico_id=m1.id,
            mes=date(2026, 12, 1),
            servicio_medico_id=srv.id,
            tipo_menu="normal",
            estado="vigente",
            version=1,
        )
        c2 = Convenio(
            medico_id=m2.id,
            mes=date(2026, 12, 1),
            servicio_medico_id=srv.id,
            tipo_menu="vegetariano",
            estado="vigente",
            version=1,
        )
        db.add_all([c1, c2])
        db.flush()

        db.add_all(
            [
                CupoComida(convenio_id=c1.id, franja_id=franjas_ids["Desayuno"], cantidad=1),
                CupoComida(convenio_id=c1.id, franja_id=franjas_ids["Almuerzo"], cantidad=2),
                CupoComida(convenio_id=c1.id, franja_id=franjas_ids["Refrigerio"], cantidad=5),
                CupoComida(convenio_id=c2.id, franja_id=franjas_ids["Almuerzo"], cantidad=5),
                FechaEspecial(
                    convenio_id=c1.id,
                    fecha=date(2026, 12, 5),  # sábado
                    franja_id=franjas_ids["Almuerzo"],
                ),
                Festivo(
                    fecha=date(2026, 12, 8),  # martes festivo
                    nombre="Inmaculada Concepción",
                    activo=True,
                    registrado_por=u_doc.id,
                    registrado_en=ahora,
                ),
            ]
        )

        ids = {
            "hoteleria": u_hot.id,
            "hoteleria_2": u_hot2.id,
            "docencia": u_doc.id,
            "nutricion": u_nut.id,
            "contrato_id": contrato.id,
            "periodo_dic_id": periodo_dic.id,
            "franjas": franjas_ids,
            "menus": menus_ids,
            "medicos": {"m1": m1.id, "m2": m2.id, "m3": m3.id},
            "convenios": {"c1": c1.id, "c2": c2.id},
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
def sesion_de_p7(app_consumos_medicos):
    _, _, fabrica = app_consumos_medicos

    def _crear(cliente: TestClient, usuario_id: int) -> dict[str, str]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        ahora = ahora_utc().replace(tzinfo=None)
        with fabrica() as db:
            db.add(
                Sesion(
                    token_hash=hash_token(token),
                    usuario_id=usuario_id,
                    csrf_hash=hash_token(csrf),
                    creada_en=ahora,
                    ultima_actividad_en=ahora,
                    vence_en=ahora + timedelta(hours=1),
                    ip="127.0.0.1",
                )
            )
            db.commit()
        cliente.cookies.set(COOKIE_SESION, token)
        cliente.cookies.set(COOKIE_CSRF, csrf)
        return {"X-CSRF-Token": csrf}

    return _crear
