"""Pruebas de `archivos.s3` y del chequeo de almacenamiento de `/salud` [LT 8.4], [guía B2 T1].

`test_el_chequeo_de_salud_queda_registrado` y las de fallo no necesitan servidor S3; la de
éxito usa el MinIO de pruebas (ver `conftest.py`) y se omite si no está configurado.
"""

from __future__ import annotations

from sgda.core import salud
from sgda.core.config import ajustes
from sgda.modulos.archivos import manejadores, s3  # noqa: F401 - importar registra el gancho


def test_el_chequeo_de_salud_queda_registrado():
    assert salud._chequeo_almacenamiento is s3.comprobar_bucket


def test_comprobar_bucket_ok(almacen_s3):
    assert s3.comprobar_bucket() is True


def test_comprobar_bucket_inexistente_da_false(almacen_s3, monkeypatch):
    monkeypatch.setattr(ajustes, "s3_bucket", "bucket-que-no-existe-xyz")
    assert s3.comprobar_bucket() is False


def test_comprobar_bucket_sin_servidor_da_false(monkeypatch):
    monkeypatch.setattr(ajustes, "s3_endpoint", "http://127.0.0.1:1")  # puerto sin servicio
    monkeypatch.setattr(ajustes, "s3_access_key", "x")
    monkeypatch.setattr(ajustes, "s3_secret_key", "x")
    s3.reiniciar_cliente()
    try:
        assert s3.comprobar_bucket() is False
    finally:
        s3.reiniciar_cliente()


def test_comprobar_bucket_sin_credenciales_da_false(monkeypatch):
    monkeypatch.setattr(ajustes, "s3_access_key", "")
    s3.reiniciar_cliente()
    try:
        assert s3.comprobar_bucket() is False
    finally:
        s3.reiniciar_cliente()


def test_eliminar_un_objeto_inexistente_no_falla(almacen_s3):
    s3.eliminar_objeto("a" * 64)  # borrar lo que no existe no es un error en S3
