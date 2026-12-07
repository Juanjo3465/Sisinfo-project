"""Interfaz del almacenamiento de objetos [ADR 007], [LT 10].

`servicio` y `depuracion` hablan con el almacén **solo** a través de este módulo; no
conocen S3 ni `boto3`. El adaptador concreto (`s3.AlmacenS3`) lo registra
`archivos.manejadores` al arrancar la web y el trabajador. Así el contrato
`boto3-solo-archivos` de `.importlinter` se cumple sin excepciones: ningún módulo que
importe `archivos.servicio` llega, ni de forma indirecta, a `boto3`. Cambiar de servidor
de objetos es escribir otro adaptador.

Los objetos se nombran por el SHA-256 (hex) de su contenido y nunca se modifican.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import BinaryIO, Protocol, runtime_checkable

from sgda.core.errores import Codigos, ErrorDominio


class AlmacenamientoNoDisponible(ErrorDominio):
    """503: el almacenamiento no responde o no está configurado. No es un bug del
    usuario: reintenta [API 1.9]."""

    http = 503
    codigo = Codigos.SERVICIO_NO_DISPONIBLE

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(
            mensaje
            or "El almacenamiento de archivos no está disponible por el momento; intenta más tarde."
        )


class ObjetoNoEncontrado(Exception):
    """La fila de `archivo` existe pero el objeto no está en el almacén (inconsistencia)."""


@runtime_checkable
class Almacen(Protocol):
    """Lo que `archivos` necesita de un servidor de objetos. Los fallos de infraestructura
    se traducen a `AlmacenamientoNoDisponible`; un objeto ausente, a `ObjetoNoEncontrado`."""

    def comprobar_bucket(self) -> bool:
        """¿Responde y existe el contenedor? Nunca lanza: lo usa `GET /salud`."""
        ...

    def subir_objeto(
        self, sha256_hex: str, flujo: BinaryIO, tamano: int, content_type: str
    ) -> None:
        """Guarda el objeto; si ya existe con esa clave, no hace nada."""
        ...

    def descargar_a(self, sha256_hex: str, destino: BinaryIO) -> None: ...

    def iterar_objeto(self, sha256_hex: str, tamano_bloque: int = 64 * 1024) -> Iterator[bytes]: ...

    def eliminar_objeto(self, sha256_hex: str) -> None:
        """Borrar un objeto que no existe no es un error."""
        ...


_almacen: Almacen | None = None


def registrar_almacen(almacen: Almacen) -> None:
    """Pone el adaptador que usará `archivos`. Lo llama `archivos.manejadores`; volver a
    llamarla reemplaza el anterior (así las pruebas pueden poner uno falso)."""
    global _almacen
    if not isinstance(almacen, Almacen):
        raise ValueError("El almacén no cumple la interfaz `Almacen`.")
    _almacen = almacen


def almacen() -> Almacen:
    """El adaptador registrado. Si nadie lo registró es un error de arranque (falta
    importar `archivos.manejadores`), no un 503 del usuario."""
    if _almacen is None:
        raise RuntimeError("No hay almacén registrado: falta importar `archivos.manejadores`.")
    return _almacen
