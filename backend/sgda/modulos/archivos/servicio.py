"""Servicio público de `archivos` (nivel 1) [LT 5.1], [LT 10], [API 5], [MD 5].

Es lo único de este módulo que otros módulos pueden importar (`import-linter`). Lo usan
`cargas` (subir y leer el archivo de una carga) y `reportes` (P11, exportaciones).

Qué hace
--------
- `guardar_archivo`: valida el contenido real, guarda el objeto en S3 por su SHA-256 y
  inserta la fila de metadatos. El objeto guardado es el archivo original, sin cambios.
- `obtener_para_descarga`: comprueba el permiso, registra la descarga en la bitácora
  y devuelve los metadatos. El endpoint `GET /archivos/{id}` (T2) arma la respuesta.
- `abrir_archivo` / `flujo_para_descarga`: lectura del contenido (para lectores y para
  la respuesta HTTP).
- `registrar_verificador_acceso`: cada dueño de una clase de archivo (`carga` →
  `cargas`, `exportacion` → P11) dice quién puede descargarla [decisión D4].

Subir a S3 dentro de un `@caso_de_uso`
--------------------------------------
La regla general prohíbe efectos externos dentro de `@caso_de_uso`, porque un deadlock
repite la función. Aquí es seguro: el objeto se nombra por su hash y es inmutable, así
que repetir la subida no cambia nada (`subir_objeto` no vuelve a subir si ya existe).
Primero se sube y después se inserta la fila, para que nunca haya una fila que apunte a
un objeto inexistente. Si la transacción se revierte puede quedar un objeto sin fila:
es inofensivo (otro archivo con el mismo contenido lo reutilizaría).
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import BinaryIO

from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.db import caso_de_uso
from sgda.core.errores import DatosInvalidos, NoEncontrado, SinPermiso
from sgda.core.seguridad import PERMISO_NEGADO, UsuarioActual, notificar_evento_seguridad
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import almacenamiento, repositorio, validacion
from sgda.modulos.archivos.almacenamiento import AlmacenamientoNoDisponible, ObjetoNoEncontrado
from sgda.modulos.archivos.excel import (
    FormulaSinValorCacheado,
    leer_celdas_excel,
    leer_celdas_xls,
    leer_celdas_xlsx,
)
from sgda.modulos.archivos.modelos import Archivo

CLASE_CARGA = "carga"
CLASE_EXPORTACION = "exportacion"
CLASES = (CLASE_CARGA, CLASE_EXPORTACION)

# Las exportaciones se depuran a los 7 días [MD 5 `archivo.expira_en`]. Regla con nombre,
# fácil de cambiar. Solo se aplica si quien guarda no indica `expira_en`.
VIGENCIA_EXPORTACION = timedelta(days=7)

ACCION_DESCARGAR = "descargar"  # [MD 14]; `archivos` no puede importar `auditoria` (mismo nivel)
_BLOQUE_LECTURA = 64 * 1024
_MEMORIA_LECTURA = 4 * 1024 * 1024


@dataclass(frozen=True)
class InfoArchivo:
    """Metadatos de un archivo, sin exponer el modelo `Archivo` a otros módulos."""

    id: int
    nombre_original: str
    clase: str
    tipo: str  # 'xls' | 'xlsx' | 'csv'
    tipo_mime: str
    tamano_bytes: int
    sha256_hex: str
    filas: int | None
    subido_por: int
    subido_en: datetime
    expira_en: datetime | None


@dataclass
class ContenidoArchivo:
    """Archivo leído de S3 en un temporal con búsqueda. Úsalo con `with` o cierra `flujo`."""

    info: InfoArchivo
    flujo: BinaryIO

    def __enter__(self) -> ContenidoArchivo:
        return self

    def __exit__(self, *_: object) -> None:
        self.flujo.close()


Verificador = Callable[[Session, UsuarioActual, InfoArchivo], bool]
_verificadores: dict[str, Verificador] = {}


def registrar_verificador_acceso(clase: str, funcion: Verificador) -> None:
    """El dueño de una clase de archivo registra quién puede descargarla (D4).
    `cargas` registra el de `carga`; P11 registrará el de `exportacion`. Si una clase
    no tiene verificador, solo la descarga quien la subió. Registrar dos veces la misma
    clase es un error de programación."""
    if clase not in CLASES:
        raise ValueError(f"Clase de archivo desconocida: {clase!r}")
    if clase in _verificadores:
        raise ValueError(f"Ya hay un verificador de acceso para la clase {clase!r}")
    _verificadores[clase] = funcion


def limpiar_verificadores() -> None:
    """Limpia el registro de verificadores de acceso (uso exclusivo en pruebas)."""
    _verificadores.clear()


def _info(archivo: Archivo) -> InfoArchivo:
    return InfoArchivo(
        id=archivo.id,
        nombre_original=archivo.nombre_original,
        clase=archivo.clase,
        tipo=validacion.TIPO_POR_MIME.get(archivo.tipo_mime, "desconocido"),
        tipo_mime=archivo.tipo_mime,
        tamano_bytes=archivo.tamano_bytes,
        sha256_hex=bytes(archivo.sha256).hex(),
        filas=archivo.filas,
        subido_por=archivo.subido_por,
        subido_en=archivo.subido_en,
        expira_en=archivo.expira_en,
    )


def _como_utc_sin_zona(instante: datetime) -> datetime:
    """Los instantes se guardan en UTC sin zona (DATETIME de MySQL) [MD 1]."""
    if instante.tzinfo is None:
        return instante
    return instante.astimezone(UTC).replace(tzinfo=None)


@dataclass(frozen=True)
class ArchivoSubido:
    """Metadatos de un archivo ya validado y subido a S3, listo para registrarse en BD."""

    tipo: str
    tipo_mime: str
    tamano_bytes: int
    sha256: bytes


def subir_archivo_s3(flujo: BinaryIO) -> ArchivoSubido:
    """Valida el contenido del flujo y lo sube a S3 sin tocar la base de datos.

    Lanza `DatosInvalidos` (400, campo `archivo`) si el contenido no es válido o pesa
    más de 20 MB, y `AlmacenamientoNoDisponible` (503) si S3 falla."""
    try:
        validado = validacion.validar_flujo(flujo)
    except validacion.ArchivoNoValido as error:
        raise DatosInvalidos({"archivo": error.mensaje}, error.mensaje) from error

    try:
        almacenamiento.almacen().subir_objeto(
            validado.sha256_hex, validado.flujo, validado.tamano_bytes, validado.tipo_mime
        )
    finally:
        validado.flujo.close()

    return ArchivoSubido(
        tipo=validado.tipo,
        tipo_mime=validado.tipo_mime,
        tamano_bytes=validado.tamano_bytes,
        sha256=validado.sha256,
    )


def registrar_archivo_subido(
    db: Session,
    *,
    nombre_original: str,
    clase: str,
    subido: ArchivoSubido,
    subido_por: int,
    expira_en: datetime | None = None,
    filas: int | None = None,
) -> InfoArchivo:
    """Inserta en BD la fila de un archivo ya subido a S3 (dentro de la transacción del
    llamador)."""
    if clase not in CLASES:
        raise ValueError(f"Clase de archivo desconocida: {clase!r}")

    ahora = _como_utc_sin_zona(ahora_utc())
    if expira_en is not None:
        vence = _como_utc_sin_zona(expira_en)
    elif clase == CLASE_EXPORTACION:
        vence = ahora + VIGENCIA_EXPORTACION
    else:
        vence = None  # solo las exportaciones expiran [MD 5]

    archivo = repositorio.crear(
        db,
        nombre_original=validacion.sanear_nombre(nombre_original),
        clase=clase,
        tipo_mime=subido.tipo_mime,
        tamano_bytes=subido.tamano_bytes,
        sha256=subido.sha256,
        filas=filas,
        subido_por=subido_por,
        subido_en=ahora,
        expira_en=vence,
    )
    return _info(archivo)


def guardar_archivo(
    db: Session,
    *,
    nombre_original: str,
    clase: str,
    flujo: BinaryIO,
    subido_por: int,
    expira_en: datetime | None = None,
    filas: int | None = None,
) -> InfoArchivo:
    """Valida, guarda en S3 y registra un archivo. Se llama dentro del caso de uso de
    quien sube (no abre ni confirma transacción).

    Lanza `DatosInvalidos` (400, campo `archivo`) si el contenido no es un xls, xlsx o
    csv válido o pesa más de 20 MB, y `AlmacenamientoNoDisponible` (503) si S3 falla.
    """
    if clase not in CLASES:
        raise ValueError(f"Clase de archivo desconocida: {clase!r}")
    subido = subir_archivo_s3(flujo)
    return registrar_archivo_subido(
        db,
        nombre_original=nombre_original,
        clase=clase,
        subido=subido,
        subido_por=subido_por,
        expira_en=expira_en,
        filas=filas,
    )


def obtener_info(db: Session, archivo_id: int) -> InfoArchivo:
    """Metadatos de un archivo, sin comprobar permisos (uso interno entre módulos:
    quien llama ya validó su propio alcance). `NoEncontrado` (404) si no existe."""
    archivo = repositorio.obtener(db, archivo_id)
    if archivo is None:
        raise NoEncontrado()
    return _info(archivo)


def obtener_infos(db: Session, ids: Iterable[int]) -> dict[int, InfoArchivo]:
    """Metadatos de varios archivos de una vez (para listas de otros módulos), sin
    comprobar permisos. Los ids que no existen no aparecen."""
    return {a.id: _info(a) for a in repositorio.obtener_varios(db, ids)}


def ids_por_nombre(
    db: Session,
    prefijo: str,
    limite: int | None = 200,
    *,
    solo_ids: Iterable[int] | None = None,
) -> list[int]:
    """Ids de archivos cuyo nombre original empieza por `prefijo` (filtro `q` de listas)."""
    return repositorio.ids_por_prefijo_de_nombre(db, prefijo, limite, solo_ids=solo_ids)


def _puede_descargar(db: Session, usuario: UsuarioActual, info: InfoArchivo) -> bool:
    verificador = _verificadores.get(info.clase)
    if verificador is not None:
        return verificador(db, usuario, info)
    return info.subido_por == usuario.id  # sin dueño registrado: solo quien lo subió


def registrar_filas(db: Session, archivo_id: int, filas: int) -> None:
    """Anota el número de filas de un archivo ya guardado. Lo llama quien lo lee
    (`cargas`, al validar), dentro de su propia transacción."""
    repositorio.actualizar_filas(db, archivo_id, filas)


def verificar_descarga(db: Session, archivo_id: int, usuario: UsuarioActual) -> InfoArchivo:
    """Valida existencia, vigencia y permiso de descarga para `GET /archivos/{id}` [LT 10].

    Lanza 404 si no existe o ya venció, y 403 (con evento de seguridad) si el usuario
    no tiene permiso. No registra en bitácora; el llamador debe abrir primero el flujo
    en S3 y luego llamar a `registrar_descarga` para no dejar trazas si S3 falla.
    """
    info = obtener_info(db, archivo_id)
    if info.expira_en is not None and info.expira_en <= _como_utc_sin_zona(ahora_utc()):
        raise NoEncontrado("El archivo ya venció y no está disponible.")
    if not _puede_descargar(db, usuario, info):
        notificar_evento_seguridad(usuario, PERMISO_NEGADO)
        raise SinPermiso()
    return info


def _registrar_descarga_en_tx(db: Session, usuario: UsuarioActual, info: InfoArchivo) -> None:
    bitacora.registrar(
        db,
        usuario,
        ACCION_DESCARGAR,
        tabla="archivo",
        registro_id=info.id,
        despues={"clase": info.clase, "tipo": info.tipo, "tamano_bytes": info.tamano_bytes},
    )


@caso_de_uso
def registrar_descarga(db: Session, usuario: UsuarioActual, info: InfoArchivo) -> None:
    """Registra la descarga en bitácora (acción `descargar`) en su propia transacción."""
    _registrar_descarga_en_tx(db, usuario, info)


@caso_de_uso
def obtener_para_descarga(db: Session, archivo_id: int, usuario: UsuarioActual) -> InfoArchivo:
    """Paso previo de `GET /archivos/{id}` [LT 10]: 404 si no existe o ya venció, 403
    (con evento de seguridad) si el usuario no tiene permiso, y si lo tiene deja la
    descarga en la bitácora (acción `descargar`) en la misma transacción.

    Un archivo vencido (exportación pasada de su `expira_en`) da 404 aunque el objeto
    todavía no se haya depurado, y se comprueba antes del permiso: quien no puede ver
    el archivo no se entera de que existió."""
    info = verificar_descarga(db, archivo_id, usuario)
    _registrar_descarga_en_tx(db, usuario, info)
    return info


def abrir_desde_info(info: InfoArchivo) -> ContenidoArchivo:
    """Descarga a un temporal con búsqueda un archivo ya consultado en BD.
    Permite leer `InfoArchivo` dentro de una transacción corta y descargar de S3 fuera
    de ella. El llamador debe cerrar el flujo (usa `with`)."""
    destino = tempfile.SpooledTemporaryFile(max_size=_MEMORIA_LECTURA)  # noqa: SIM115
    try:
        almacenamiento.almacen().descargar_a(info.sha256_hex, destino)
    except ObjetoNoEncontrado as error:
        destino.close()
        raise AlmacenamientoNoDisponible() from error
    except BaseException:
        destino.close()
        raise
    destino.seek(0)
    return ContenidoArchivo(info=info, flujo=destino)


def abrir_archivo(db: Session, archivo_id: int) -> ContenidoArchivo:
    """Descarga el archivo a un temporal con búsqueda, para los lectores de `cargas`
    (xlsx y xls necesitan poder buscar dentro del archivo). Sin comprobar permisos. El
    llamador debe cerrar el flujo (usa `with`)."""
    return abrir_desde_info(obtener_info(db, archivo_id))


def flujo_para_descarga(info: InfoArchivo) -> Iterator[bytes]:
    """Bytes exactos del archivo, por bloques, para una respuesta HTTP en streaming.
    Abre el objeto **antes** de devolver: si falta o S3 falla, el error sale ahora
    (503) y no a mitad de la respuesta."""
    iterador = almacenamiento.almacen().iterar_objeto(info.sha256_hex, _BLOQUE_LECTURA)
    try:
        primero = next(iterador, b"")
    except ObjetoNoEncontrado as error:
        raise AlmacenamientoNoDisponible() from error
    return _seguir(primero, iterador)


def _seguir(primero: bytes, iterador: Iterator[bytes]) -> Iterator[bytes]:
    """Entrega el primer bloque y el resto; al terminar o cortarse la respuesta (el
    cliente cierra la conexión) cierra el objeto de S3."""
    try:
        yield primero
        yield from iterador
    finally:
        iterador.close()  # type: ignore[attr-defined]


__all__ = [
    "CLASES",
    "CLASE_CARGA",
    "CLASE_EXPORTACION",
    "VIGENCIA_EXPORTACION",
    "AlmacenamientoNoDisponible",
    "ArchivoSubido",
    "ContenidoArchivo",
    "FormulaSinValorCacheado",
    "InfoArchivo",
    "abrir_archivo",
    "abrir_desde_info",
    "flujo_para_descarga",
    "guardar_archivo",
    "ids_por_nombre",
    "leer_celdas_excel",
    "leer_celdas_xls",
    "leer_celdas_xlsx",
    "limpiar_verificadores",
    "obtener_info",
    "obtener_infos",
    "obtener_para_descarga",
    "registrar_archivo_subido",
    "registrar_descarga",
    "registrar_filas",
    "registrar_verificador_acceso",
    "subir_archivo_s3",
    "verificar_descarga",
]
