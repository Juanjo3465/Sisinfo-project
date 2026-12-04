"""Acceso a datos de `archivo` [MD 5]. Único lugar que lee y escribe esa tabla."""

from __future__ import annotations

from datetime import datetime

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
