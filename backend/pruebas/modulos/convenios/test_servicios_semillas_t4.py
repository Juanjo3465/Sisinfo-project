"""Pruebas de T4 de P6: servicios públicos para P7, resumen de Inicio para Docencia
(`GET /panel` como `cmendez`) y semillas idempotentes (`sgda.semillas.convenios`)
[guía P6 T4], [SUP S-07, S-12]."""

from __future__ import annotations

import secrets
from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.seguridad import COOKIE_CSRF, COOKIE_SESION, hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.main import crear_app
from sgda.modulos.acceso.modelos import Sesion, Usuario
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.convenios.modelos import Convenio, CupoComida, Festivo, Medico, ServicioMedico
from sgda.modulos.parametros.modelos import Franja
from sgda.semillas import Contexto, aplicar


def _aplicar_semillas_completas(fabrica_sesion_pruebas) -> Contexto:
    clave = hash_contrasena("ClaveDemo#2026")
    with fabrica_sesion_pruebas() as db:
        ctx = Contexto(db=db, entorno="desarrollo", clave_hash=clave)
        aplicar(ctx, ["core", "acceso", "parametros", "convenios"])
        return ctx


def _cliente_como(app, fabrica_sesion_pruebas, nombre_usuario: str) -> TestClient:
    token_sesion = secrets.token_urlsafe(24)
    token_csrf = secrets.token_urlsafe(24)
    ahora = ahora_utc().replace(tzinfo=None)
    with fabrica_sesion_pruebas() as db:
        u = db.scalars(select(Usuario).where(Usuario.usuario == nombre_usuario)).one()
        db.add(
            Sesion(
                usuario_id=u.id,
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


def test_s07_semillas_convenios_idempotentes_y_festivos_2026_2027(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)

    ctx1 = _aplicar_semillas_completas(fabrica_sesion_pruebas)
    assert ctx1.creados > 0

    # Segunda corrida: idempotente, no duplica nada
    with fabrica_sesion_pruebas() as db:
        ctx2 = Contexto(db=db, entorno="desarrollo", clave_hash=ctx1.clave_hash)
        aplicar(ctx2, ["convenios"])
        assert ctx2.creados == 0

    with fabrica_sesion_pruebas() as db:
        festivos_2026 = db.scalars(
            select(Festivo).where(
                Festivo.fecha >= date(2026, 1, 1), Festivo.fecha <= date(2026, 12, 31)
            )
        ).all()
        festivos_2027 = db.scalars(
            select(Festivo).where(
                Festivo.fecha >= date(2027, 1, 1), Festivo.fecha <= date(2027, 12, 31)
            )
        ).all()
        assert len(festivos_2026) == 18
        assert len(festivos_2027) == 18

        convenios_dic = db.scalars(select(Convenio).where(Convenio.mes == date(2026, 12, 1))).all()
        assert len(convenios_dic) == 5
        assert any(c.estado == "terminado" for c in convenios_dic)
        assert any(c.tipo_menu == "vegetariano" for c in convenios_dic)

        # Verificar cupos de Comida/Cena en cupo_comida (alias P2 "Comida" ↔ "cena")
        med_0010 = db.scalar(select(Medico).where(Medico.documento == "0010987654"))
        assert med_0010 is not None
        conv_0010 = next(c for c in convenios_dic if c.medico_id == med_0010.id)
        cupos_0010 = db.execute(
            select(Franja.nombre, CupoComida.cantidad)
            .join(Franja, Franja.id == CupoComida.franja_id)
            .where(CupoComida.convenio_id == conv_0010.id)
        ).all()
        cupos_por_nombre = {nombre.lower(): cantidad for nombre, cantidad in cupos_0010}
        assert cupos_por_nombre.get("comida") == 10
        assert cupos_por_nombre.get("desayuno") == 20
        assert cupos_por_nombre.get("almuerzo") == 20

    # Verificar vía HTTP GET /festivos?anio=2026
    app = crear_app()

    def _sesion():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion
    cliente_doc = _cliente_como(app, fabrica_sesion_pruebas, "cmendez")
    r = cliente_doc.get("/api/v1/festivos?anio=2026")
    assert r.status_code == 200
    assert len(r.json()["elementos"]) == 18


def test_s12_servicios_medicos_catalogo_independiente(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)

    _aplicar_semillas_completas(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        servicios = db.scalars(select(ServicioMedico)).all()
        assert len(servicios) == 6
        assert any(s.nombre == "ENDOCRINOLOGÍA" for s in servicios)


def test_contrato_publico_p7_y_panel_docencia_cmendez(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)

    _aplicar_semillas_completas(fabrica_sesion_pruebas)

    with fabrica_sesion_pruebas() as db:
        # buscar_medico_por_documento conserva ceros iniciales
        med = convenios_servicio.buscar_medico_por_documento(db, "0010987654")
        assert med is not None
        assert med["documento"] == "0010987654"
        assert convenios_servicio.buscar_medico_por_documento(db, "999999999") is None

        # obtener_convenio_mes devuelve cupos y fechas especiales para P7
        conv = convenios_servicio.obtener_convenio_mes(db, med["id"], date(2026, 12, 15))
        assert conv is not None
        assert conv["estado"] == "vigente"
        assert conv["tipo_menu"] == "normal"
        assert len(conv["cupos"]) >= 2
        assert len(conv["fechas_especiales"]) == 2

        # es_dia_habil usa los festivos activos en BD (S-07)
        assert convenios_servicio.es_dia_habil(db, date(2026, 12, 8)) is False  # festivo
        assert convenios_servicio.es_dia_habil(db, date(2026, 12, 5)) is False  # sábado
        assert convenios_servicio.es_dia_habil(db, date(2026, 12, 9)) is True  # miércoles hábil

    # GET /panel como cmendez devuelve el resumen de Docencia sin datos personales
    from sgda.modulos.convenios.resumen import resumen_docencia
    from sgda.modulos.inicio import servicio as inicio_servicio

    inicio_servicio.registrar_resumen("docencia", resumen_docencia)
    app = crear_app()

    def _sesion():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion
    cliente = _cliente_como(app, fabrica_sesion_pruebas, "cmendez")
    r_panel = cliente.get("/api/v1/panel")
    assert r_panel.status_code == 200
    cuerpo = r_panel.json()
    ids_bloques = {b["id"] for b in cuerpo["bloques"]}
    assert {"convenios_vigentes", "festivos_anio", "ultimos_cambios_convenios"} <= ids_bloques
    assert "0010987654" not in str(cuerpo)
    assert "GÓMEZ" not in str(cuerpo)
