"""Tablas de `parametros` [MD 6]: contrato, presupuesto, catálogo, costos,
impuestos, franjas, periodos. Dueño: P2. Tipos y ayuda de FK en `core.tipos`.
"""

from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    Index,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdNormal, InstanteUTC, dinero_unitario, fk


def _decimal(precision: int, escala: int) -> Numeric:
    return Numeric(precision, escala, asdecimal=True)


class Contrato(Base):
    __tablename__ = "contrato"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    numero: Mapped[str] = mapped_column(String(40))
    contratista: Mapped[str] = mapped_column(String(120))
    nombre: Mapped[str] = mapped_column(String(120))
    vigente_desde: Mapped[date] = mapped_column(Date)
    vigente_hasta: Mapped[date] = mapped_column(Date)
    valor_total: Mapped[object] = mapped_column(_decimal(16, 2))
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class VigenciaPresupuestal(Base):
    __tablename__ = "vigencia_presupuestal"

    contrato_id: Mapped[int] = fk("contrato.id", primary_key=True)
    anio: Mapped[int] = mapped_column(SMALLINT(unsigned=True), primary_key=True)
    valor: Mapped[object] = mapped_column(_decimal(16, 2))
    motivo: Mapped[str] = mapped_column(String(255))


class MenuDieta(Base):
    __tablename__ = "menu_dieta"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    contrato_id: Mapped[int] = fk("contrato.id")
    categoria: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(80))
    # Generada para comparar con los archivos de Dinámica (minúsculas).
    nombre_normalizado: Mapped[str] = mapped_column(
        String(80), Computed("lower(nombre)", persisted=True)
    )
    codigo: Mapped[str | None] = mapped_column(String(20))
    descripcion: Mapped[str | None] = mapped_column(String(255))
    cantidad_maxima: Mapped[int | None] = mapped_column(IdNormal)
    sin_servicio: Mapped[bool] = mapped_column(Boolean, default=False)
    disponible_desde: Mapped[date] = mapped_column(Date)
    disponible_hasta: Mapped[date | None] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint(
            "categoria in ('dieta','menu_medico','adicional')", name="categoria_valida"
        ),
        # NULL en codigo no choca (MySQL permite varios NULL en un único).
        UniqueConstraint("contrato_id", "categoria", "nombre", name="menu_nombre"),
        UniqueConstraint("contrato_id", "codigo", name="menu_codigo"),
    )


class Costo(Base):
    __tablename__ = "costo"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    menu_dieta_id: Mapped[int] = fk("menu_dieta.id")
    franja_id: Mapped[int | None] = fk("franja.id")
    valor: Mapped[object] = mapped_column(dinero_unitario())
    vigente_desde: Mapped[date] = mapped_column(Date)
    vigente_hasta: Mapped[date | None] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    incremento_id: Mapped[int | None] = fk("incremento_precio.id")
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)

    __table_args__ = (Index("menu_franja_desde", "menu_dieta_id", "franja_id", "vigente_desde"),)


class IncrementoPrecio(Base):
    __tablename__ = "incremento_precio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    contrato_id: Mapped[int] = fk("contrato.id")
    porcentaje: Mapped[object] = mapped_column(_decimal(7, 4))
    categoria: Mapped[str | None] = mapped_column(String(20))
    desde: Mapped[date] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)


class Impuesto(Base):
    __tablename__ = "impuesto"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    concepto: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(80))
    porcentaje: Mapped[object] = mapped_column(_decimal(5, 2))
    vigente_desde: Mapped[date] = mapped_column(Date)
    vigente_hasta: Mapped[date | None] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint("concepto in ('dieta','adicional','menu_medico')", name="concepto_valido"),
    )


class MenuFranja(Base):
    __tablename__ = "menu_franja"

    menu_dieta_id: Mapped[int] = fk("menu_dieta.id", primary_key=True)
    franja_id: Mapped[int] = fk("franja.id", primary_key=True)


class Franja(Base):
    __tablename__ = "franja"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    contrato_id: Mapped[int] = fk("contrato.id")
    tipo: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(40))
    orden: Mapped[int] = mapped_column(IdNormal)
    aplica_a: Mapped[str] = mapped_column(String(20))
    anterior_id: Mapped[int | None] = fk("franja.id")
    siguiente_id: Mapped[int | None] = fk("franja.id")
    activa: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("tipo in ('normal','intermedia')", name="tipo_valido"),
        CheckConstraint("aplica_a in ('pacientes','medicos','ambos')", name="aplica_valido"),
    )


class HorarioFranja(Base):
    __tablename__ = "horario_franja"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    franja_id: Mapped[int] = fk("franja.id")
    desde: Mapped[time] = mapped_column(Time)
    hasta: Mapped[time] = mapped_column(Time)
    vigente_desde: Mapped[date] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)


class ReglaFranja(Base):
    __tablename__ = "regla_franja"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    franja_id: Mapped[int] = fk("franja.id")
    antelacion_corte_min: Mapped[int] = mapped_column(IdNormal)
    ventana_dietas_min: Mapped[int] = mapped_column(IdNormal)
    vigente_desde: Mapped[date] = mapped_column(Date)
    motivo: Mapped[str] = mapped_column(String(255))
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)

    __table_args__ = (UniqueConstraint("franja_id", "vigente_desde", name="franja_vigente"),)


class Periodo(Base):
    __tablename__ = "periodo"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    contrato_id: Mapped[int] = fk("contrato.id")
    nombre: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(20))
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    observacion: Mapped[str | None] = mapped_column(String(255))
    estado: Mapped[str] = mapped_column(String(20))
    cierre_forma: Mapped[str | None] = mapped_column(String(20))
    cerrado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    cerrado_por: Mapped[int | None] = fk("usuario.id")
    justificacion_cierre: Mapped[str | None] = mapped_column(Text)
    aprobado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    aprobado_por: Mapped[int | None] = fk("usuario.id")
    bloqueado_por_trabajo: Mapped[int | None] = fk("trabajo.id", grande=True)
    bloqueo_vence_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("tipo in ('mensual','quincenal','especial')", name="tipo_valido"),
        CheckConstraint(
            "estado in ('abierto','cerrando','en_revision','aprobado')", name="estado_valido"
        ),
        CheckConstraint(
            "cierre_forma is null or cierre_forma in ('automatico','manual')",
            name="cierre_valido",
        ),
        Index("desde_hasta", "desde", "hasta"),
    )


class CambioPeriodo(Base):
    __tablename__ = "cambio_periodo"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    periodo_id: Mapped[int] = fk("periodo.id")
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    de_estado: Mapped[str] = mapped_column(String(20))
    a_estado: Mapped[str] = mapped_column(String(20))
    usuario_id: Mapped[int | None] = fk("usuario.id")
    justificacion: Mapped[str | None] = mapped_column(Text)
