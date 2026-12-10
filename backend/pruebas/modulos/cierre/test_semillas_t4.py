"""Pruebas de la semilla de cierre (P9): periodo en revisión con novedades y ajuste."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from sgda.core.seguridad import hash_contrasena
from sgda.semillas import Contexto, aplicar

_GRUPOS = ["core", "acceso", "parametros", "cierre"]


@pytest.fixture
def entorno(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _ctx(db):
    return Contexto(db=db, entorno="desarrollo", clave_hash=hash_contrasena("clave-de-prueba"))


def _contar(fabrica, sql):
    with fabrica() as db:
        return db.execute(text(sql)).scalar_one()


def test_semilla_cierre_crea_periodo_novedades_y_ajuste(entorno):
    with entorno() as db:
        aplicar(_ctx(db), _GRUPOS)
    assert _contar(entorno, "SELECT COUNT(*) FROM periodo WHERE estado='en_revision'") == 1
    # Una novedad de cada uno de los 8 tipos.
    assert _contar(entorno, "SELECT COUNT(DISTINCT tipo) FROM novedad") == 8
    assert _contar(entorno, "SELECT COUNT(*) FROM novedad") == 8
    assert _contar(entorno, "SELECT COUNT(*) FROM ajuste WHERE accion='valor'") == 1
    # Cada novedad tiene al menos un destino.
    assert _contar(entorno, "SELECT COUNT(*) FROM novedad_destino") >= 8


def test_semilla_cierre_idempotente(entorno):
    with entorno() as db:
        aplicar(_ctx(db), _GRUPOS)
    n1 = _contar(entorno, "SELECT COUNT(*) FROM novedad")
    with entorno() as db:
        aplicar(_ctx(db), _GRUPOS)
    assert _contar(entorno, "SELECT COUNT(*) FROM novedad") == n1
    assert _contar(entorno, "SELECT COUNT(*) FROM periodo WHERE estado='en_revision'") == 1
