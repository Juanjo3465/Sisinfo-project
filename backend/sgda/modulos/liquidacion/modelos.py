"""Tablas de `liquidacion` [MD 13]: servicios prestados y fotos de liquidación.
Dueño: P10. Tipos y FK en `core.tipos`.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, dinero_total, dinero_unitario, fk

# Referencias de origen: exactamente una (o un ajuste) por servicio prestado.
_UNA_REFERENCIA = (
    "(dieta_programada_id is not null) + (observacion_dieta_id is not null) + "
    "(peticion_extra_id is not null) + (comida_medico_id is not null) + "
    "(ajuste_id is not null) = 1"
)


class ServicioPrestado(Base):
    __tablename__ = "servicio_prestado"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    periodo_id: Mapped[int] = fk("periodo.id")
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int] = fk("franja.id")
    area_id: Mapped[int | None] = fk("area.id")
    servicio_id: Mapped[int | None] = fk("servicio.id")
    seccion_id: Mapped[int | None] = fk("seccion.id")
    especialidad_id: Mapped[int | None] = fk("especialidad.id")
    concepto: Mapped[str] = mapped_column(String(20))
    subcategoria: Mapped[str] = mapped_column(String(20))
    menu_dieta_id: Mapped[int] = fk("menu_dieta.id")
    solicitante: Mapped[str] = mapped_column(String(20))
    solicitado_por: Mapped[int | None] = fk("usuario.id")
    origen: Mapped[str] = mapped_column(String(20))
    cantidad: Mapped[int] = mapped_column(IdNormal)
    costo_id: Mapped[int] = fk("costo.id")
    valor_unitario: Mapped[object] = mapped_column(dinero_unitario())
    valor: Mapped[object] = mapped_column(dinero_total())
    impuesto_porcentaje: Mapped[object] = mapped_column(Numeric(5, 2, asdecimal=True))
    valor_impuesto: Mapped[object] = mapped_column(dinero_total())
    liquidable: Mapped[bool] = mapped_column(Boolean)
    motivo_no_liquidable: Mapped[str | None] = mapped_column(String(30))
    tardio: Mapped[bool] = mapped_column(Boolean)
    prioridad_orden: Mapped[int | None] = mapped_column(SMALLINT)
    estado: Mapped[str] = mapped_column(String(20))
    dieta_programada_id: Mapped[int | None] = fk("dieta_programada.id", grande=True)
    observacion_dieta_id: Mapped[int | None] = fk("observacion_dieta.id", grande=True)
    peticion_extra_id: Mapped[int | None] = fk("peticion_extra.id", grande=True)
    comida_medico_id: Mapped[int | None] = fk("comida_medico.id")
    ajuste_id: Mapped[int | None] = fk("ajuste.id")
    clave_origen: Mapped[str] = mapped_column(String(60), unique=True)

    __table_args__ = (
        CheckConstraint("concepto in ('dieta','adicional','menu_medico')", name="concepto_valido"),
        CheckConstraint(
            "subcategoria in ('hospitalizacion','urgencias','observacion','producto',"
            "'dieta_adicional','comida_medico')",
            name="subcategoria_valida",
        ),
        CheckConstraint(
            "solicitante in ('dinamica','nutricion','enfermeria','contingencia','hoteleria')",
            name="solicitante_valido",
        ),
        CheckConstraint("origen in ('sistema','contingencia','ajuste')", name="origen_valido"),
        CheckConstraint("estado in ('vigente','anulado')", name="estado_valido"),
        CheckConstraint(_UNA_REFERENCIA, name="una_referencia_origen"),
        Index("fecha_concepto", "fecha", "concepto"),
        Index("especialidad_fecha", "especialidad_id", "fecha"),
        Index("periodo_liquidable", "periodo_id", "liquidable"),
        Index("servicio_fecha", "servicio_id", "fecha"),
        Index("franja_fecha", "franja_id", "fecha"),
    )


class Liquidacion(Base):
    __tablename__ = "liquidacion"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    periodo_id: Mapped[int] = fk("periodo.id")
    estado: Mapped[str] = mapped_column(String(20))
    calculada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    subtotal: Mapped[object] = mapped_column(dinero_total())
    impuestos: Mapped[object] = mapped_column(dinero_total())
    valor_ajustes: Mapped[object] = mapped_column(dinero_total())
    total: Mapped[object] = mapped_column(Numeric(16, 2, asdecimal=True))
    registros: Mapped[int] = mapped_column(IdNormal)
    ajustes_incluidos: Mapped[int] = mapped_column(IdNormal)

    __table_args__ = (
        CheckConstraint("estado in ('provisional','final')", name="estado_valido"),
        UniqueConstraint("periodo_id", "estado", name="periodo_estado"),
    )


class LiquidacionResumen(Base):
    __tablename__ = "liquidacion_resumen"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    liquidacion_id: Mapped[int] = fk("liquidacion.id")
    dimension: Mapped[str] = mapped_column(String(20))
    valor_dimension: Mapped[str] = mapped_column(String(60))
    registros: Mapped[int] = mapped_column(IdNormal)
    valor: Mapped[object] = mapped_column(dinero_total())

    __table_args__ = (
        CheckConstraint(
            "dimension in ('concepto','subcategoria','area','servicio','seccion',"
            "'especialidad','franja','producto','solicitante')",
            name="dimension_valida",
        ),
    )
