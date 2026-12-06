"""Acceso a datos de `archivo` [MD 5]. Único lugar que lee y escribe esa tabla."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sgda.modulos.archivos.modelos import Archivo


def crear(
    db: Session,
    *,
    nombre_original: str,
    clase: str,
    tipo_mime: str,
    tamano_bytes: int,
    sha256: bytes,
    filas: int | None,
    subido_por: int,
    subido_en: datetime,
    expira_en: datetime | None,
) -> Archivo:
    """Inserta la fila y hace `flush` para tener su `id`. No confirma: la transacción
    es del caso de uso que llama."""
    archivo = Archivo(
        nombre_original=nombre_original,
        clase=clase,
        tipo_mime=tipo_mime,
        tamano_bytes=tamano_bytes,
        sha256=sha256,
        filas=filas,
        subido_por=subido_por,
        subido_en=subido_en,
        expira_en=expira_en,
    )
    db.add(archivo)
    db.flush()
    return archivo


def obtener(db: Session, archivo_id: int) -> Archivo | None:
    return db.get(Archivo, archivo_id)


def obtener_varios(db: Session, ids: Iterable[int]) -> list[Archivo]:
    ids = set(ids)
    if not ids:
        return []
    return list(db.scalars(select(Archivo).where(Archivo.id.in_(ids))))


def ids_por_prefijo_de_nombre(db: Session, prefijo: str, limite: int) -> list[int]:
    patron = prefijo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return list(
        db.scalars(
            select(Archivo.id)
            .where(Archivo.nombre_original.like(patron, escape="\\"))
            .order_by(Archivo.id.desc())
            .limit(limite)
        )
    )


def actualizar_filas(db: Session, archivo_id: int, filas: int) -> None:
    """Guarda cuántas filas tiene el archivo (lo sabe quien lo lee, después de subirlo)."""
    archivo = db.get(Archivo, archivo_id)
    if archivo is not None:
        archivo.filas = filas
        db.flush()


def hashes_vencidos(db: Session, *, ahora: datetime, desde: datetime, limite: int) -> list[bytes]:
    """SHA-256 distintos de exportaciones cuyo `expira_en` cayó en `[desde, ahora)`,
    las más recientes primero. Solo lectura: las filas no se borran (RNF-07)."""
    filas = db.execute(
        select(Archivo.sha256)
        .where(
            Archivo.clase == "exportacion",
            Archivo.expira_en.is_not(None),
            Archivo.expira_en >= desde,
            Archivo.expira_en < ahora,
        )
        .group_by(Archivo.sha256)
        .order_by(func.max(Archivo.expira_en).desc())
        .limit(limite)
    ).all()
    return [bytes(fila[0]) for fila in filas]


def hay_otra_referencia_vigente(db: Session, sha256: bytes, ahora: datetime) -> bool:
    """¿Alguna fila con el mismo contenido sigue necesitando el objeto? Sí si es una
    carga, una exportación sin vencimiento o una exportación todavía vigente."""
    existe = db.execute(
        select(Archivo.id)
        .where(
            Archivo.sha256 == sha256,
            or_(
                Archivo.clase != "exportacion",
                Archivo.expira_en.is_(None),
                Archivo.expira_en >= ahora,
            ),
        )
        .limit(1)
    ).first()
    return existe is not None
