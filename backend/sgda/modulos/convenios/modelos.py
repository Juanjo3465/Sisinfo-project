"""Tablas de `convenios` [MD 10]: médicos, servicios, convenios por mes, cupos,
fechas especiales, festivos. Dueño: P6. Tipos y FK en `core.tipos`.

`cambio_convenio.fila_carga_id` apunta a `fila_carga` (grupo posterior): FK por
texto; la creación real va en la migración única final.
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
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mysql import JSON, SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdNormal, InstanteUTC, fk


class Medico(Base):
    __tablename__ = "medico"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    documento: Mapped[str] = mapped_column(String(20), unique=True)
    nombre_completo: Mapped[str] = mapped_column(String(120))


class ServicioMedico(Base):
    __tablename__ = "servicio_medico"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120))
    nombre_normalizado: Mapped[str] = mapped_column(
        String(120), Computed("lower(nombre)", persisted=True), unique=True
    )


class Convenio(Base):
    __tablename__ = "convenio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    medico_id: Mapped[int] = fk("medico.id")
    mes: Mapped[date] = mapped_column(Date)
    servicio_medico_id: Mapped[int | None] = fk("servicio_medico.id")
    tipo_menu: Mapped[str] = mapped_column(String(20))
    observaciones: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(20))
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("tipo_menu in ('normal','vegetariano')", name="tipo_menu_valido"),
        CheckConstraint("estado in ('vigente','terminado')", name="estado_valido"),
        UniqueConstraint("medico_id", "mes", name="medico_mes"),
        Index("mes_estado", "mes", "estado"),
    )


class CupoComida(Base):
    __tablename__ = "cupo_comida"

    convenio_id: Mapped[int] = fk("convenio.id", primary_key=True)
    franja_id: Mapped[int] = fk("franja.id", primary_key=True)
    cantidad: Mapped[int] = mapped_column(SMALLINT)


class FechaEspecial(Base):
    __tablename__ = "fecha_especial"

    convenio_id: Mapped[int] = fk("convenio.id", primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    franja_id: Mapped[int] = fk("franja.id", primary_key=True)

    __table_args__ = (Index("fecha", "fecha"),)


class Festivo(Base):
    __tablename__ = "festivo"

    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    activo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)


class CambioConvenio(Base):
    __tablename__ = "cambio_convenio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    convenio_id: Mapped[int] = fk("convenio.id")
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    cambio: Mapped[str] = mapped_column(String(20))
    antes: Mapped[dict | None] = mapped_column(JSON)
    despues: Mapped[dict | None] = mapped_column(JSON)
    origen: Mapped[str] = mapped_column(String(20))
    fila_carga_id: Mapped[int | None] = fk("fila_carga.id", grande=True)
    usuario_id: Mapped[int] = fk("usuario.id")
    motivo: Mapped[str | None] = mapped_column(String(255))

    __table_args__ = (
        CheckConstraint(
            "cambio in ('creado','cupos','fechas_especiales','tipo_menu','servicio',"
            "'observaciones','terminado')",
            name="cambio_valido",
        ),
        CheckConstraint("origen in ('formulario','excel')", name="origen_valido"),
        Index("convenio_en", "convenio_id", "en"),
    )
