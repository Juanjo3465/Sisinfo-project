"""Tabla `envio` [MD 9]: despacho por sección o individual. Dueño: P5.

FK a `fila_carga` (cargas, grupo posterior) por texto; la creación real va en la
migración única final.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdNormal, InstanteUTC, fk


class Envio(Base):
    __tablename__ = "envio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int] = fk("franja.id")
    servicio_id: Mapped[int] = fk("servicio.id")
    seccion_id: Mapped[int | None] = fk("seccion.id")
    modo: Mapped[str] = mapped_column(String(20))
    version_id: Mapped[int | None] = fk("version_programacion.id")
    origen: Mapped[str] = mapped_column(String(20))
    fila_carga_id: Mapped[int | None] = fk("fila_carga.id", grande=True)
    elementos: Mapped[int] = mapped_column(IdNormal)
    tardio: Mapped[bool] = mapped_column(Boolean)
    confirmado_por: Mapped[int] = fk("usuario.id")
    confirmado_en: Mapped[datetime] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint("modo in ('seccion','individual')", name="modo_valido"),
        CheckConstraint("origen in ('sistema','contingencia')", name="origen_valido"),
        Index("fecha_servicio", "fecha", "servicio_id"),
        Index("fecha_franja", "fecha", "franja_id"),
        Index("seccion_fecha", "seccion_id", "fecha"),
    )
