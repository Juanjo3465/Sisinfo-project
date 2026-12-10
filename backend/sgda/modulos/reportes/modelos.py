"""Tabla `reporte` [MD 13]: reportes guardados como datos. Dueño: P11."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Index, String
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdNormal, InstanteUTC, fk


class Reporte(Base):
    __tablename__ = "reporte"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(String(20))
    periodo_id: Mapped[int | None] = fk("periodo.id")
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    datos: Mapped[dict] = mapped_column(JSON)
    generado_por: Mapped[int | None] = fk("usuario.id")
    generado_en: Mapped[datetime] = mapped_column(InstanteUTC)
    vigente: Mapped[bool] = mapped_column(Boolean)

    __table_args__ = (
        CheckConstraint("tipo in ('liquidacion','desempeno')", name="tipo_valido"),
        # D8: no único (un periodo guarda varias fotos por tipo: la de cierre, la final
        # y la del periodo actual); sirve para el bloqueo FOR UPDATE al guardar.
        Index("ix_reporte_periodo_tipo", "periodo_id", "tipo"),
    )
