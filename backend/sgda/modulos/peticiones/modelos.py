"""Tabla `peticion_extra` [MD 8]: adicionales y cambios de dieta. Dueño: P4.

Únicos condicionales con columna generada que vale NULL cuando la regla no aplica
(MySQL permite varios NULL en un único) [MD 1], [MD 15]. FK a `fila_carga` (cargas,
grupo posterior) por texto; la creación real va en la migración única final.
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
)
from sqlalchemy.dialects.mysql import SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk

_CLAVE_UNICA = (
    "case when estado <> 'cancelada' "
    "then concat_ws('·', paciente_id, menu_dieta_id, fecha, franja_id) else null end"
)
_CLAVE_CAMBIO_DIETA = (
    "case when es_dieta and estado <> 'cancelada' "
    "then concat_ws('·', paciente_id, fecha, franja_id) else null end"
)


class PeticionExtra(Base):
    __tablename__ = "peticion_extra"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    paciente_id: Mapped[int] = fk("paciente.id", grande=True)
    servicio_id: Mapped[int] = fk("servicio.id")
    seccion_id: Mapped[int] = fk("seccion.id")
    cama_id: Mapped[int | None] = fk("cama.id")
    menu_dieta_id: Mapped[int] = fk("menu_dieta.id")
    es_dieta: Mapped[bool] = mapped_column(Boolean)
    cantidad: Mapped[int] = mapped_column(IdNormal)
    fecha: Mapped[date] = mapped_column(Date)
    entrega_tipo: Mapped[str] = mapped_column(String(10))
    hora_entrega: Mapped[datetime] = mapped_column(InstanteUTC)
    franja_id: Mapped[int] = fk("franja.id")
    editable_hasta: Mapped[datetime | None] = mapped_column(InstanteUTC)
    justificacion: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(20))
    prioridad_orden: Mapped[int | None] = mapped_column(SMALLINT)
    criterio_prioridad_id: Mapped[int | None] = fk("criterio_prioridad.id")
    registrada_por: Mapped[int] = fk("usuario.id")
    registrada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    vista_por_cocina_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    # D7: último cambio por PATCH (hito «modificada» del seguimiento y avisos).
    modificada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    modificada_por: Mapped[int | None] = fk("usuario.id")
    cancelada_por: Mapped[int | None] = fk("usuario.id")
    cancelada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    motivo_cancelacion: Mapped[str | None] = mapped_column(String(30))
    envio_id: Mapped[int | None] = fk("envio.id")
    marcada_por: Mapped[int | None] = fk("usuario.id")
    marcada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    justificacion_marca: Mapped[str | None] = mapped_column(Text)
    fila_carga_id: Mapped[int | None] = fk("fila_carga.id", grande=True)
    clave_unica: Mapped[str | None] = mapped_column(
        String(80), Computed(_CLAVE_UNICA, persisted=True), unique=True
    )
    clave_cambio_dieta: Mapped[str | None] = mapped_column(
        String(60), Computed(_CLAVE_CAMBIO_DIETA, persisted=True), unique=True
    )
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("entrega_tipo in ('ahora','franja','hora')", name="entrega_valida"),
        CheckConstraint(
            "estado in ('registrada','enviada','cancelada','no_elaborada','no_entregada')",
            name="estado_valido",
        ),
        CheckConstraint(
            "motivo_cancelacion is null or "
            "motivo_cancelacion in ('usuario','cambio_de_dieta','novedad')",
            name="motivo_valido",
        ),
        Index("servicio_fecha", "servicio_id", "fecha"),
        Index("fecha_franja_estado", "fecha", "franja_id", "estado"),
        Index("paciente_fecha_franja", "paciente_id", "fecha", "franja_id"),
        Index("estado_vista", "estado", "vista_por_cocina_en"),
    )
