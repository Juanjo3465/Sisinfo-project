"""Pruebas de la depuración de exportaciones vencidas [TP-04], [guía B2 T2]."""

from __future__ import annotations

import importlib
from datetime import timedelta

import pytest

from sgda.core import tareas
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import depuracion, manejadores, s3
from sgda.modulos.archivos.s3 import AlmacenamientoNoDisponible

from .conftest import claves_en_bucket
from .test_servicio import CONTENIDOS, _guardar

CSV_A = CONTENIDOS["csv"]
CSV_B = b"cama;dieta\r\n202;Otra\r\n"


@pytest.fixture(autouse=True)
def _fabrica(monkeypatch, fabrica_sesion_pruebas):
    monkeypatch.setattr(depuracion, "FabricaSesion", fabrica_sesion_pruebas)


def _bucket():
    from sgda.core.config import ajustes

    return ajustes.s3_bucket


def _vencida(fabrica, usuario, contenido, hace, clase="exportacion"):
    return _guardar(fabrica, usuario, contenido, clase=clase, expira_en=ahora_utc() - hace)


def test_borra_el_objeto_de_una_exportacion_vencida(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    info = _vencida(fabrica_sesion_pruebas, dos_usuarios[0], CSV_A, timedelta(days=1))
    depuracion.depurar_exportaciones(ahora_utc())
    assert claves_en_bucket(almacen_s3, _bucket()) == []
    assert info.id  # la fila se conserva (RNF-07)


def test_no_toca_vigentes_ni_cargas(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    u = dos_usuarios[0]
    vigente = _guardar(fabrica_sesion_pruebas, u, CSV_A, clase="exportacion")
    carga = _guardar(fabrica_sesion_pruebas, u, CSV_B, clase="carga")
    depuracion.depurar_exportaciones(ahora_utc())
    assert sorted(claves_en_bucket(almacen_s3, _bucket())) == sorted(
        [vigente.sha256_hex, carga.sha256_hex]
    )


def test_objeto_compartido_con_carga_o_vigente_se_conserva(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    u = dos_usuarios[0]
    _vencida(fabrica_sesion_pruebas, u, CSV_A, timedelta(days=1))
    carga = _guardar(fabrica_sesion_pruebas, u, CSV_A, clase="carga")
    _vencida(fabrica_sesion_pruebas, u, CSV_B, timedelta(days=1))
    _guardar(fabrica_sesion_pruebas, u, CSV_B, clase="exportacion")  # vigente
    depuracion.depurar_exportaciones(ahora_utc())
    assert len(claves_en_bucket(almacen_s3, _bucket())) == 2
    assert carga.sha256_hex in claves_en_bucket(almacen_s3, _bucket())


def test_fuera_de_la_ventana_de_30_dias_no_se_toca(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    _vencida(fabrica_sesion_pruebas, dos_usuarios[0], CSV_A, timedelta(days=31))
    depuracion.depurar_exportaciones(ahora_utc())
    assert len(claves_en_bucket(almacen_s3, _bucket())) == 1


def test_es_idempotente(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    _vencida(fabrica_sesion_pruebas, dos_usuarios[0], CSV_A, timedelta(days=1))
    depuracion.depurar_exportaciones(ahora_utc())
    depuracion.depurar_exportaciones(ahora_utc())
    assert claves_en_bucket(almacen_s3, _bucket()) == []


def test_un_fallo_de_s3_no_impide_borrar_los_demas_y_se_avisa(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios, monkeypatch
):
    u = dos_usuarios[0]
    mala = _vencida(fabrica_sesion_pruebas, u, CSV_A, timedelta(days=1))
    _vencida(fabrica_sesion_pruebas, u, CSV_B, timedelta(days=2))
    real = s3.eliminar_objeto

    def eliminar(clave):
        if clave == mala.sha256_hex:
            raise AlmacenamientoNoDisponible()
        real(clave)

    monkeypatch.setattr(s3, "eliminar_objeto", eliminar)
    with pytest.raises(AlmacenamientoNoDisponible):
        depuracion.depurar_exportaciones(ahora_utc())
    assert claves_en_bucket(almacen_s3, _bucket()) == [mala.sha256_hex]


def test_el_gancho_queda_registrado(monkeypatch):
    monkeypatch.setattr(tareas, "_gancho_exportaciones", None)
    importlib.reload(manejadores)
    assert tareas._gancho_exportaciones is depuracion.depurar_exportaciones
