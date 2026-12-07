"""Fixtures de las pruebas de `cargas` [LT 13.2]. Reusan los de `archivos` (S3 de pruebas,
dos usuarios sintéticos) y ponen un lector falso registrado. Las pruebas de integración
necesitan `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*`; sin ellos se omiten."""

from __future__ import annotations

from dataclasses import replace

import pytest

from sgda.modulos.cargas import servicio

from ..archivos.conftest import almacen_s3, dos_usuarios  # noqa: F401
from .lector_falso import LectorFalso

PERMISO = "convenios.cargar"


@pytest.fixture
def lector(monkeypatch):
    """Registros de `cargas` limpios y un `LectorFalso` de tipo `convenios`."""
    monkeypatch.setattr(servicio, "_lectores", {})
    monkeypatch.setattr(servicio, "_verificador_periodo", None)
    monkeypatch.setattr(servicio, "_verificador_corte", None)
    monkeypatch.setattr(servicio, "_resolutores", {})
    falso = LectorFalso("convenios", PERMISO)
    servicio.registrar_lector(falso)
    servicio.registrar_verificador_periodo(lambda db, fecha: None)
    return falso


@pytest.fixture
def quien_carga(dos_usuarios):  # noqa: F811
    """Usuario con el permiso de cargar convenios, y otro sin ningún permiso."""
    con_permiso, sin_permiso = dos_usuarios
    return replace(con_permiso, permisos=frozenset({PERMISO})), sin_permiso


@pytest.fixture
def trabajos_en_pruebas(monkeypatch, fabrica_sesion_pruebas):
    """Apunta el trabajador y la idempotencia a la base de pruebas."""
    monkeypatch.setattr("sgda.core.trabajos.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    from sgda.modulos.auditoria import manejadores  # noqa: F401 - registra la bitácora
