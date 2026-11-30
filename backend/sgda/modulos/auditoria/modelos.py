"""Tabla `bitacora` [MD 14]: registro legal de solo inserción.

Alto volumen -> `id` BIGINT UNSIGNED. `accion` es un conjunto abierto (cada
paquete agrega las suyas), por eso no lleva `CHECK`. No tiene claves foráneas: es
un registro histórico que debe sobrevivir aunque el registro referenciado cambie.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Index, String
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC


class Bitacora(Base):
    __tablename__ = "bitacora"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    usuario_id: Mapped[int | None] = mapped_column(IdNormal)
    rol: Mapped[str | None] = mapped_column(String(40))
    ip: Mapped[str | None] = mapped_column(String(45))  # cabe una IPv6
    accion: Mapped[str] = mapped_column(String(40), nullable=False)
    tabla: Mapped[str | None] = mapped_column(String(64))
    registro_id: Mapped[int | None] = mapped_column(IdGrande)
    antes: Mapped[dict | None] = mapped_column(JSON)
    despues: Mapped[dict | None] = mapped_column(JSON)
    id_peticion: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        Index("tabla_registro", "tabla", "registro_id"),
        Index("usuario_en", "usuario_id", "en"),
        Index("en", "en"),
    )
