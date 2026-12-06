"""Fixtures de las pruebas de `archivos` [LT 13.2].

Además de MySQL (`SGDA_TEST_BD_URL`), las pruebas de integración necesitan un servidor S3
(en dev/CI, el MinIO de `infra/docker-compose.yml`). Se configuran con variables de
entorno; si faltan, esas pruebas se omiten y las unitarias siguen corriendo:

    SGDA_TEST_S3_ENDPOINT     p. ej. http://127.0.0.1:9000
    SGDA_TEST_S3_ACCESS_KEY   p. ej. sgda-dev
    SGDA_TEST_S3_SECRET_KEY   p. ej. sgda-dev-cambia-esto
    SGDA_TEST_S3_BUCKET       opcional (por defecto «sgda-test»)

`pruebas/` no lo revisa import-linter, por eso aquí sí se puede importar `boto3` para
preparar el bucket y mirar su contenido directamente.
"""

from __future__ import annotations

import os
from datetime import date, datetime

import boto3
import pytest
from botocore.client import Config
from botocore.exceptions import ClientError

from sgda.core.config import ajustes
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.archivos import almacenamiento, s3


@pytest.fixture
def almacen_s3(monkeypatch):
    """Apunta el módulo a un bucket de pruebas **vacío** y devuelve un cliente de boto3
    para mirarlo. Se omite si no hay servidor S3 configurado."""
    endpoint = os.environ.get("SGDA_TEST_S3_ENDPOINT")
    acceso = os.environ.get("SGDA_TEST_S3_ACCESS_KEY")
    secreto = os.environ.get("SGDA_TEST_S3_SECRET_KEY")
    if not (endpoint and acceso and secreto):
        pytest.skip("SGDA_TEST_S3_* no definidas; se omiten las pruebas con S3")
    bucket = os.environ.get("SGDA_TEST_S3_BUCKET", "sgda-test")

    monkeypatch.setattr(ajustes, "s3_endpoint", endpoint)
    monkeypatch.setattr(ajustes, "s3_access_key", acceso)
    monkeypatch.setattr(ajustes, "s3_secret_key", secreto)
    monkeypatch.setattr(ajustes, "s3_bucket", bucket)
    s3.reiniciar_cliente()
    monkeypatch.setattr(almacenamiento, "_almacen", s3.ALMACEN)

    cliente = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=ajustes.s3_region,
        aws_access_key_id=acceso,
        aws_secret_access_key=secreto,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )
    try:
        cliente.create_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["Error"]["Code"] not in (
            "BucketAlreadyOwnedByYou",
            "BucketAlreadyExists",
        ):
            raise
    _vaciar_bucket(cliente, bucket)
    yield cliente
    _vaciar_bucket(cliente, bucket)
    s3.reiniciar_cliente()


def _vaciar_bucket(cliente, bucket: str) -> None:
    for pagina in cliente.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for objeto in pagina.get("Contents", []):
            cliente.delete_object(Bucket=bucket, Key=objeto["Key"])


def claves_en_bucket(cliente, bucket: str) -> list[str]:
    respuesta = cliente.list_objects_v2(Bucket=bucket)
    return [objeto["Key"] for objeto in respuesta.get("Contents", [])]


def _crear_usuario(db, rol: Rol, nombre: str, documento: str) -> Usuario:
    usuario = Usuario(
        usuario=nombre,
        nombre_completo=nombre.title(),
        documento=documento,
        correo=f"{nombre}@example.test",
        rol_id=rol.id,
        estado="activo",
        acceso_desde=date(2020, 1, 1),
        contrasena_hash="no-se-usa",
        contrasena_cambiada_en=datetime(2026, 1, 1),
        debe_cambiar_contrasena=False,
        creado_en=datetime(2026, 1, 1),
        version=1,
    )
    db.add(usuario)
    db.flush()
    return usuario


def _actual(usuario: Usuario) -> UsuarioActual:
    return UsuarioActual(
        id=usuario.id,
        usuario=usuario.usuario,
        nombre=usuario.nombre_completo,
        rol="nutricion",
        rol_base="nutricion",
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )


@pytest.fixture
def dos_usuarios(fabrica_sesion_pruebas, esquema_creable):
    """Dos usuarios sintéticos de la misma base: quien sube y otra persona."""
    with fabrica_sesion_pruebas() as db, db.begin():
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(rol)
        db.flush()
        quien_sube = _crear_usuario(db, rol, "usubidor", "100")
        otra = _crear_usuario(db, rol, "uotra", "200")
        return _actual(quien_sube), _actual(otra)
