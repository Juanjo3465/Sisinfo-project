"""Tabla `archivo` [MD 5]: metadatos de los objetos en MinIO/S3. Dueño: B2.
El objeto en sí vive en MinIO (nombrado por su sha256); aquí solo los metadatos.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Index, String
from sqlalchemy.dialects.mysql import BINARY
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class Archivo(Base):
    __tablename__ = "archivo"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    nombre_original: Mapped[str] = mapped_column(String(200))
    clase: Mapped[str] = mapped_column(String(20))
    tipo_mime: Mapped[str] = mapped_column(String(100))
    tamano_bytes: Mapped[int] = mapped_column(IdGrande)
    sha256: Mapped[bytes] = mapped_column(BINARY(32))
    filas: Mapped[int | None] = mapped_column(IdNormal)
    subido_por: Mapped[int] = fk("usuario.id")
    subido_en: Mapped[datetime] = mapped_column(InstanteUTC)
    expira_en: Mapped[datetime | None] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint("clase in ('carga','exportacion')", name="clase_valida"),
        Index("ix_archivo_sha256", "sha256"),
        Index("ix_archivo_clase_expira", "clase", "expira_en"),
    )
