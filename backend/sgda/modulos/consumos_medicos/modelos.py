"""Tablas de `consumos_medicos` [MD 11]: marcaciones y comidas de médicos.
Dueño: P7. Tipos y FK en `core.tipos`.

`fila_carga` (cargas) se declara por texto; la creación real va en la migración
única final.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    Index,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class Marcacion(Base):
    __tablename__ = "marcacion"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    medico_id: Mapped[int] = fk("medico.id")
    marcada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int | None] = fk("franja.id")
    fila_carga_id: Mapped[int] = fk("fila_carga.id", grande=True)

    __table_args__ = (
        UniqueConstraint("medico_id", "marcada_en", name="medico_marcada"),
        Index("fecha_medico", "fecha", "medico_id"),
    )


class ComidaMedico(Base):
    __tablename__ = "comida_medico"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    medico_id: Mapped[int] = fk("medico.id")
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int] = fk("franja.id")
    menu_dieta_id: Mapped[int] = fk("menu_dieta.id")
    menu_de_convenio: Mapped[bool] = mapped_column(Boolean)
    origen: Mapped[str] = mapped_column(String(20))
    fila_carga_id: Mapped[int | None] = fk("fila_carga.id", grande=True)
    convenio_id: Mapped[int | None] = fk("convenio.id")
    estado_convenio: Mapped[str] = mapped_column(String(20))
    marcacion_id: Mapped[int | None] = fk("marcacion.id", grande=True)
    anulada: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Generada: liquidable si está dentro del convenio y tiene marcación (una comida anulada
    # siempre limpia `marcacion_id` y `convenio_id`, y se excluye de recálculos y cruces).
    liquidable: Mapped[bool] = mapped_column(
        Boolean,
        Computed("estado_convenio = 'dentro' and marcacion_id is not null", persisted=True),
    )
    registrada_por: Mapped[int] = fk("usuario.id")
    registrada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("origen in ('sistema','contingencia')", name="origen_valido"),
        CheckConstraint(
            "estado_convenio in ('dentro','sin_convenio','sobre_limite','fuera_de_fecha')",
            name="estado_convenio_valido",
        ),
        UniqueConstraint("medico_id", "fecha", "franja_id", name="medico_fecha_franja"),
        UniqueConstraint("marcacion_id", name="uq_comida_medico_marcacion"),
        Index("fecha_franja", "fecha", "franja_id"),
        Index("medico_fecha", "medico_id", "fecha"),
    )


class CambioComida(Base):
    __tablename__ = "cambio_comida"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    comida_medico_id: Mapped[int] = fk("comida_medico.id")
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    campo: Mapped[str] = mapped_column(String(60))
    valor_anterior: Mapped[str | None] = mapped_column(String(255))
    valor_nuevo: Mapped[str | None] = mapped_column(String(255))
    motivo: Mapped[str | None] = mapped_column(String(255))
    usuario_id: Mapped[int] = fk("usuario.id")
