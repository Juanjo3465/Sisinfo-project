"""Tablas de `cierre` [MD 12]: novedades, destinos, seguimiento y ajustes.
Dueño: P8/P9. Tipos y FK en `core.tipos`. FK a `carga` (grupo posterior) por texto.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, dinero_total, fk


class Novedad(Base):
    __tablename__ = "novedad"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    periodo_id: Mapped[int] = fk("periodo.id")
    tipo: Mapped[str] = mapped_column(String(30))
    momento: Mapped[str] = mapped_column(String(20))
    clave: Mapped[str] = mapped_column(String(120))
    origen: Mapped[str] = mapped_column(String(20))
    fecha_servicio: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int | None] = fk("franja.id")
    servicio_id: Mapped[int | None] = fk("servicio.id")
    seccion_id: Mapped[int | None] = fk("seccion.id")
    paciente_id: Mapped[int | None] = fk("paciente.id", grande=True)
    medico_id: Mapped[int | None] = fk("medico.id")
    dieta_programada_id: Mapped[int | None] = fk("dieta_programada.id", grande=True)
    observacion_dieta_id: Mapped[int | None] = fk("observacion_dieta.id", grande=True)
    peticion_extra_id: Mapped[int | None] = fk("peticion_extra.id", grande=True)
    comida_medico_id: Mapped[int | None] = fk("comida_medico.id")
    que_paso: Mapped[str] = mapped_column(String(255))
    justificacion_origen: Mapped[str | None] = mapped_column(Text)
    registros_afectados: Mapped[int] = mapped_column(IdNormal)
    valor_en_juego: Mapped[object] = mapped_column(Numeric(12, 2, asdecimal=True))
    estado: Mapped[str] = mapped_column(String(30))
    cerrada_por_carga_id: Mapped[int | None] = fk("carga.id")
    detectada_por_carga_id: Mapped[int | None] = fk("carga.id")
    resolucion_observacion: Mapped[str | None] = mapped_column(Text)
    resuelta_por: Mapped[int | None] = fk("usuario.id")
    resuelta_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    # use_alter: rompe el ciclo novedad <-> ajuste (ajuste.novedad_id -> novedad).
    ajuste_id: Mapped[int | None] = fk("ajuste.id", use_alter=True)
    detectada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint(
            "tipo in ('muchas_peticiones','cambio_dieta_enviada','no_elaborada',"
            "'no_entregada','envio_sin_confirmar','comida_sin_convenio',"
            "'comida_sobre_limite','diferencia_biometrico')",
            name="tipo_valido",
        ),
        CheckConstraint("momento in ('operativa','cierre')", name="momento_valido"),
        CheckConstraint("origen in ('pacientes','medicos')", name="origen_valido"),
        CheckConstraint(
            "estado in ('abierta','resuelta_se_paga','resuelta_no_se_paga','cerrada')",
            name="estado_valido",
        ),
        UniqueConstraint("periodo_id", "clave", name="periodo_clave"),
        Index("periodo_estado_tipo", "periodo_id", "estado", "tipo"),
        Index("fecha_estado", "fecha_servicio", "estado"),
    )


class NovedadDestino(Base):
    __tablename__ = "novedad_destino"

    novedad_id: Mapped[int] = fk("novedad.id", primary_key=True)
    rol_codigo: Mapped[str] = mapped_column(String(30), primary_key=True)


class SeguimientoNovedad(Base):
    __tablename__ = "seguimiento_novedad"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    novedad_id: Mapped[int] = fk("novedad.id")
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    descripcion: Mapped[str] = mapped_column(String(255))
    usuario_id: Mapped[int | None] = fk("usuario.id")


class Ajuste(Base):
    __tablename__ = "ajuste"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    periodo_id: Mapped[int] = fk("periodo.id")
    novedad_id: Mapped[int | None] = fk("novedad.id")
    accion: Mapped[str] = mapped_column(String(20))
    concepto: Mapped[str | None] = mapped_column(String(20))
    observacion: Mapped[str] = mapped_column(Text)
    registros: Mapped[int] = mapped_column(IdNormal)
    valor: Mapped[object] = mapped_column(dinero_total())
    registrado_por: Mapped[int] = fk("usuario.id")
    registrado_en: Mapped[datetime] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint("accion in ('anadir','anular','modificar','valor')", name="accion_valida"),
        CheckConstraint(
            "concepto is null or concepto in ('dieta','adicional','menu_medico','otro')",
            name="concepto_valido",
        ),
    )


class AjusteDetalle(Base):
    __tablename__ = "ajuste_detalle"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    ajuste_id: Mapped[int] = fk("ajuste.id")
    tabla: Mapped[str] = mapped_column(String(40))
    registro_id: Mapped[int] = mapped_column(IdGrande)
    antes: Mapped[dict | None] = mapped_column(JSON)
    despues: Mapped[dict | None] = mapped_column(JSON)
