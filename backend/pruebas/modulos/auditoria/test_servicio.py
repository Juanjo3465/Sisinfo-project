"""Pruebas del servicio de bitácora [MD 14], [API 1.11], [guía B1 T8]."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import text

from sgda.core.db import caso_de_uso
from sgda.core.registro import id_peticion_var
from sgda.modulos.auditoria import servicio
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
