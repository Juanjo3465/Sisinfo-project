"""Cliente S3: **único** archivo del backend que importa `boto3` [ADR 007], [LT 10].

Lo verifica el contrato `boto3-solo-archivos` de `.importlinter`. Si algún día cambia
el servidor de objetos (MinIO, SeaweedFS, Ceph, un NAS con pasarela S3), solo se toca
este archivo y la configuración `S3_*`.

- Los objetos se nombran por su **SHA-256** (hex) y **nunca se modifican**: la clave no
  lleva datos personales [LT 11.5]. Subir dos veces el mismo contenido es un no-op.
- S3 **no se expone al navegador** ni se emiten URLs prefirmadas: todo pasa por el
  backend [ADR 003].
- El cifrado en reposo lo da el servidor de objetos [LT 11.5]; aquí no se envían
  cabeceras SSE (fallarían en un MinIO sin KMS).
- Los fallos de infraestructura se traducen a `AlmacenamientoNoDisponible` (503) y el
  detalle va al registro técnico sin datos personales [LT 11.6].
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache
from typing import Any, BinaryIO

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from sgda.core.config import ajustes
from sgda.modulos.archivos.almacenamiento import AlmacenamientoNoDisponible, ObjetoNoEncontrado

_log = logging.getLogger("sgda.archivos")

_CODIGOS_NO_ENCONTRADO = frozenset({"404", "NoSuchKey", "NotFound"})


def _crear_cliente(conexion_s: int, lectura_s: int, intentos: int) -> Any:
    if not ajustes.s3_access_key or not ajustes.s3_secret_key:
        _log.error("el almacenamiento S3 no tiene credenciales configuradas")
        raise AlmacenamientoNoDisponible()
    return boto3.client(
        "s3",
        endpoint_url=ajustes.s3_endpoint,
        region_name=ajustes.s3_region,
        aws_access_key_id=ajustes.s3_access_key,
        aws_secret_access_key=ajustes.s3_secret_key,
        config=Config(
            signature_version="s3v4",
            # MinIO y la mayoría de servidores S3 propios usan direccionamiento por ruta.
            s3={"addressing_style": "path"},
            connect_timeout=conexion_s,
            read_timeout=lectura_s,
            retries={"max_attempts": intentos, "mode": "standard"},
            # Sin sumas de verificación extra: los servidores S3 compatibles no siempre
            # las aceptan. La integridad la da el SHA-256 que ya calcula `validacion`.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


@lru_cache
def _cliente() -> Any:
    return _crear_cliente(conexion_s=5, lectura_s=60, intentos=3)


@lru_cache
def _cliente_salud() -> Any:
    # Tiempos cortos y sin reintentos: `/salud` debe fallar rápido, no colgarse [LT 8.4].
    return _crear_cliente(conexion_s=2, lectura_s=3, intentos=1)


def reiniciar_cliente() -> None:
    """Descarta los clientes guardados (las pruebas cambian la configuración)."""
    _cliente.cache_clear()
    _cliente_salud.cache_clear()


def _codigo_error(error: Exception) -> str:
    if isinstance(error, ClientError):
        return str(error.response.get("Error", {}).get("Code", "desconocido"))
    return type(error).__name__


def _fallo(operacion: str, sha256_hex: str, error: Exception) -> AlmacenamientoNoDisponible:
    # Solo el prefijo del hash y el código: nunca el contenido ni el nombre del archivo.
    _log.error(
        "fallo de almacenamiento (%s, objeto=%s, codigo=%s)",
        operacion,
        sha256_hex[:12],
        _codigo_error(error),
    )
    return AlmacenamientoNoDisponible()


def _no_existe(error: ClientError) -> bool:
    return str(error.response.get("Error", {}).get("Code", "")) in _CODIGOS_NO_ENCONTRADO


def comprobar_bucket() -> bool:
    """Chequeo de almacenamiento de `GET /salud` [LT 8.4]: un `head_bucket`, que no
    escribe nada. Nunca lanza: devuelve `False` si el bucket no responde o falta."""
    try:
        _cliente_salud().head_bucket(Bucket=ajustes.s3_bucket)
    except (BotoCoreError, ClientError, AlmacenamientoNoDisponible) as error:
        _log.warning("el almacenamiento no responde en /salud (codigo=%s)", _codigo_error(error))
        return False
    return True


def subir_objeto(sha256_hex: str, flujo: BinaryIO, tamano: int, content_type: str) -> None:
    """Guarda el objeto con su hash como clave. Si ya existe (mismo contenido) no lo
    vuelve a subir: el objeto es inmutable, así que repetir la operación no cambia nada
    (es seguro aunque un `@caso_de_uso` se reintente por deadlock)."""
    cliente = _cliente()
    try:
        try:
            cliente.head_object(Bucket=ajustes.s3_bucket, Key=sha256_hex)
            return
        except ClientError as error:
            if not _no_existe(error):
                raise
        flujo.seek(0)
        cliente.put_object(
            Bucket=ajustes.s3_bucket,
            Key=sha256_hex,
            Body=flujo,
            ContentLength=tamano,
            ContentType=content_type,
        )
    except (BotoCoreError, ClientError) as error:
        raise _fallo("subir", sha256_hex, error) from error


def descargar_a(sha256_hex: str, destino: BinaryIO) -> None:
    """Copia el objeto completo en `destino` (un archivo temporal) para lectores que
    necesitan un archivo con búsqueda (xlsx/xls)."""
    cliente = _cliente()
    try:
        cliente.download_fileobj(ajustes.s3_bucket, sha256_hex, destino)
    except ClientError as error:
        if _no_existe(error):
            _log.error("objeto ausente en S3 (objeto=%s)", sha256_hex[:12])
            raise ObjetoNoEncontrado(sha256_hex) from error
        raise _fallo("descargar", sha256_hex, error) from error
    except BotoCoreError as error:
        raise _fallo("descargar", sha256_hex, error) from error


def iterar_objeto(sha256_hex: str, tamano_bloque: int = 64 * 1024) -> Iterator[bytes]:
    """Entrega el objeto por bloques, para responder una descarga sin cargarlo entero.
    El objeto se abre al empezar a iterar; si no existe, lanza `ObjetoNoEncontrado`."""
    cliente = _cliente()
    try:
        cuerpo = cliente.get_object(Bucket=ajustes.s3_bucket, Key=sha256_hex)["Body"]
    except ClientError as error:
        if _no_existe(error):
            _log.error("objeto ausente en S3 (objeto=%s)", sha256_hex[:12])
            raise ObjetoNoEncontrado(sha256_hex) from error
        raise _fallo("descargar", sha256_hex, error) from error
    except BotoCoreError as error:
        raise _fallo("descargar", sha256_hex, error) from error
    try:
        yield from cuerpo.iter_chunks(tamano_bloque)
    except (BotoCoreError, ClientError) as error:
        raise _fallo("descargar", sha256_hex, error) from error
    finally:
        cuerpo.close()


def eliminar_objeto(sha256_hex: str) -> None:
    """Borra el objeto. Quien lo llame debe asegurarse de que ninguna otra fila de
    `archivo` apunte al mismo hash (dos archivos con el mismo contenido comparten
    objeto). Borrar uno que no existe no es un error en S3."""
    cliente = _cliente()
    try:
        cliente.delete_object(Bucket=ajustes.s3_bucket, Key=sha256_hex)
    except (BotoCoreError, ClientError) as error:
        raise _fallo("eliminar", sha256_hex, error) from error


class AlmacenS3:
    """Adaptador de `almacenamiento.Almacen` sobre las funciones de este módulo. Cada
    método busca la función al llamarla, así las pruebas pueden sustituirla."""

    def comprobar_bucket(self) -> bool:
        return comprobar_bucket()

    def subir_objeto(
        self, sha256_hex: str, flujo: BinaryIO, tamano: int, content_type: str
    ) -> None:
        subir_objeto(sha256_hex, flujo, tamano, content_type)

    def descargar_a(self, sha256_hex: str, destino: BinaryIO) -> None:
        descargar_a(sha256_hex, destino)

    def iterar_objeto(self, sha256_hex: str, tamano_bloque: int = 64 * 1024) -> Iterator[bytes]:
        return iterar_objeto(sha256_hex, tamano_bloque)

    def eliminar_objeto(self, sha256_hex: str) -> None:
        eliminar_objeto(sha256_hex)


ALMACEN = AlmacenS3()
