"""Pruebas del servicio de bitácora [MD 14], [API 1.11], [guía B1 T8]."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from sgda.core import seguridad
from sgda.core.db import caso_de_uso
from sgda.core.registro import id_peticion_var
from sgda.modulos.auditoria import servicio
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.auditoria.servicio import Acciones

# bitacora.usuario_id no tiene FK (registro histórico), así que un id cualquiera vale.
_USUARIO = SimpleNamespace(id=1, rol="hoteleria", ip="10.0.0.5")


def _contar(db) -> int:
    return db.execute(text("SELECT COUNT(*) FROM bitacora")).scalar_one()


def test_registrar_en_caso_de_uso_deja_fila_con_id_peticion(
    fabrica_sesion_pruebas, esquema_creable
):
    token = id_peticion_var.set("rid-t8")
    try:

        @caso_de_uso
        def cuerpo(db):
            servicio.registrar(db, _USUARIO, Acciones.CREAR, tabla="contrato", registro_id=5)

        with fabrica_sesion_pruebas() as db:
            cuerpo(db)
        with fabrica_sesion_pruebas() as db:
            fila = db.execute(
                text("SELECT accion, usuario_id, rol, id_peticion FROM bitacora")
            ).one()
    finally:
        id_peticion_var.reset(token)

    assert fila.accion == "crear"
    assert fila.usuario_id == 1
    assert fila.rol == "hoteleria"
    assert fila.id_peticion == "rid-t8"


def test_si_el_caso_de_uso_falla_no_queda_fila(fabrica_sesion_pruebas, esquema_creable):
    @caso_de_uso
    def cuerpo(db):
        servicio.registrar(db, _USUARIO, Acciones.CREAR, tabla="contrato", registro_id=5)
        raise RuntimeError("falla a mitad")

    with fabrica_sesion_pruebas() as db, pytest.raises(RuntimeError):
        cuerpo(db)
    with fabrica_sesion_pruebas() as db:
        assert _contar(db) == 0


def test_evento_de_seguridad_sobrevive_al_rollback(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    # registrar_evento_seguridad usa su propia sesión; la de pruebas vía monkeypatch.
    monkeypatch.setattr(servicio, "FabricaSesion", fabrica_sesion_pruebas)

    @caso_de_uso
    def cuerpo(db):
        servicio.registrar_evento_seguridad(_USUARIO, Acciones.PERMISO_NEGADO, tabla="ajuste")
        raise RuntimeError("403, se revierte el caso de uso")

    with fabrica_sesion_pruebas() as db, pytest.raises(RuntimeError):
        cuerpo(db)
    with fabrica_sesion_pruebas() as db:
        fila = db.execute(text("SELECT accion FROM bitacora")).one()
    assert fila.accion == "permiso_negado"


def test_diferencias_deja_solo_campos_cambiados():
    antes, despues = servicio.diferencias({"a": 1, "b": 2, "c": 3}, {"a": 1, "b": 9, "c": 3})
    assert antes == {"b": 2}
    assert despues == {"b": 9}


class _Estado(Enum):
    REGISTRADA = "registrada"


def _primera_fila(fabrica):
    with fabrica() as db:
        return db.execute(select(Bitacora)).scalars().one()


def test_tipos_no_serializables_se_guardan_de_forma_estable(
    fabrica_sesion_pruebas, esquema_creable
):
    despues = {
        "valor": Decimal("18400.50"),
        "fecha": date(2026, 1, 15),
        "cuando": datetime(2026, 1, 15, 10, 0, 0),
        "estado": _Estado.REGISTRADA,
        "activo": True,
        "firma": b"\x00\x01",
    }

    @caso_de_uso
    def cuerpo(db):
        servicio.registrar(db, _USUARIO, Acciones.MODIFICAR, tabla="ajuste", despues=despues)

    with fabrica_sesion_pruebas() as db:
        cuerpo(db)  # no debe lanzar al serializar el JSON
    fila = _primera_fila(fabrica_sesion_pruebas)
    assert fila.despues["valor"] == "18400.50"  # Decimal -> texto, sin perder precisión
    assert fila.despues["fecha"] == "2026-01-15"
    assert fila.despues["cuando"] == "2026-01-15T10:00:00"
    assert fila.despues["estado"] == "registrada"  # Enum -> su valor
    assert fila.despues["activo"] is True
    assert fila.despues["firma"] == "***"  # bytes no se guardan crudos


def test_campos_sensibles_se_enmascaran(fabrica_sesion_pruebas, esquema_creable):
    despues = {
        "usuario": "npardo",
        "contrasena_hash": "$argon2id$v=19$m=19456...",
        "token": "secreto-123",
        "csrf_token": "abc",
        "clave_unica": "no-es-secreto",  # "clave" sola no se enmascara
    }

    @caso_de_uso
    def cuerpo(db):
        servicio.registrar(db, _USUARIO, Acciones.MODIFICAR, tabla="usuario", despues=despues)

    with fabrica_sesion_pruebas() as db:
        cuerpo(db)
    fila = _primera_fila(fabrica_sesion_pruebas)
    assert fila.despues["usuario"] == "npardo"
    assert fila.despues["contrasena_hash"] == "***"
    assert fila.despues["token"] == "***"
    assert fila.despues["csrf_token"] == "***"
    assert fila.despues["clave_unica"] == "no-es-secreto"


def test_ingreso_fallido_guarda_ip_e_indicador_sin_usuario(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr(servicio, "FabricaSesion", fabrica_sesion_pruebas)
    servicio.registrar_evento_seguridad(None, Acciones.INGRESO_FALLIDO, ip="203.0.113.7")
    fila = _primera_fila(fabrica_sesion_pruebas)
    assert fila.accion == "ingreso_fallido"
    assert fila.ip == "203.0.113.7"
    assert fila.usuario_id is None  # no hay usuario ni texto del intento


def test_un_fallo_del_logger_no_tumba_la_respuesta(monkeypatch):
    # Si registrar el evento falla (base caída), el 403/401 NO debe volverse 500.
    def explota(usuario, accion, ip=""):
        raise RuntimeError("base caída")

    monkeypatch.setattr(seguridad, "_registradores", [explota])
    seguridad.notificar_evento_seguridad(None, "permiso_negado", ip="1.2.3.4")  # no lanza
