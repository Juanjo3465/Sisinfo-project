"""Tablas de `cargas` [MD 5]: flujo común de cargas (no conoce ningún formato).
Dueño: B2. Tipos y FK en `core.tipos`.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Index, String, UniqueConstraint
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class Carga(Base):
    __tablename__ = "carga"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(String(30))
    generado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    subtipo: Mapped[str | None] = mapped_column(String(10))
    cargada_por: Mapped[int] = fk("usuario.id")
    cargada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    periodo_id: Mapped[int | None] = fk("periodo.id")
    fecha_servicio: Mapped[date | None] = mapped_column(Date)
    franja_id: Mapped[int | None] = fk("franja.id")
    tardia: Mapped[bool] = mapped_column(Boolean)
    motivo: Mapped[str | None] = mapped_column(String(255))
    campos: Mapped[dict | None] = mapped_column(JSON)  # `campos_requeridos` del formulario
    filas_leidas: Mapped[int] = mapped_column(IdNormal)
    filas_validas: Mapped[int] = mapped_column(IdNormal)
    filas_con_error: Mapped[int] = mapped_column(IdNormal)
    filas_novedad: Mapped[int] = mapped_column(IdNormal)
    estado: Mapped[str] = mapped_column(String(20))
    mensaje_rechazo: Mapped[str | None] = mapped_column(String(255))
    descartada_por: Mapped[int | None] = fk("usuario.id")
    descartada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint(
            "tipo in ('dinamica_hospitalizacion','dinamica_urgencias',"
            "'censo_hospitalizacion','censo_urgencias','convenios','biometrico',"
            "'contingencia')",
            name="tipo_valido",
        ),
        CheckConstraint(
            "estado in ('validando','rechazada','por_corregir','lista','aplicando',"
            "'incluida','publicada','descartada')",
            name="estado_valido",
        ),
        Index("tipo_cargada", "tipo", "cargada_en"),
        Index("ix_carga_cargada_en_id", "cargada_en", "id"),
        Index("fecha_franja_estado", "fecha_servicio", "franja_id", "estado"),
        Index("periodo_estado", "periodo_id", "estado"),
    )


class CargaArchivo(Base):
    __tablename__ = "carga_archivo"

    carga_id: Mapped[int] = fk("carga.id", primary_key=True)
    archivo_id: Mapped[int] = fk("archivo.id", grande=True, primary_key=True)


class CargaAlcance(Base):
    __tablename__ = "carga_alcance"

    carga_id: Mapped[int] = fk("carga.id", primary_key=True)
    seccion_id: Mapped[int] = fk("seccion.id", primary_key=True)


class FilaCarga(Base):
    __tablename__ = "fila_carga"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    carga_id: Mapped[int] = fk("carga.id")
    numero_fila: Mapped[int] = mapped_column(IdNormal)
    datos_originales: Mapped[dict] = mapped_column(JSON)
    seccion_id: Mapped[int | None] = fk("seccion.id")
    paciente_id: Mapped[int | None] = fk("paciente.id", grande=True)
    cama_id: Mapped[int | None] = fk("cama.id")
    medico_id: Mapped[int | None] = fk("medico.id")
    fecha: Mapped[date | None] = mapped_column(Date)
    franja_id: Mapped[int | None] = fk("franja.id")
    menu_dieta_id: Mapped[int | None] = fk("menu_dieta.id")
    cantidad: Mapped[int | None] = mapped_column(IdNormal)
    resultado: Mapped[str | None] = mapped_column(String(20))
    estado: Mapped[str] = mapped_column(String(20))

    __table_args__ = (
        CheckConstraint(
            "resultado is null or resultado in ('nuevo','modificado','terminado','sin_cambios')",
            name="resultado_valido",
        ),
        CheckConstraint(
            "estado in ('valida','con_error','novedad','corregida','incluida','descartada')",
            name="estado_valido",
        ),
        UniqueConstraint("carga_id", "numero_fila", name="carga_numero"),
        Index("carga_estado_id", "carga_id", "estado", "id"),
    )


class ObservacionCarga(Base):
    __tablename__ = "observacion_carga"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    fila_carga_id: Mapped[int] = fk("fila_carga.id", grande=True)
    tipo: Mapped[str] = mapped_column(String(30))
    campo: Mapped[str] = mapped_column(String(60))
    valor_archivo: Mapped[str | None] = mapped_column(String(255))
    que_corregir: Mapped[str] = mapped_column(String(255))
    sugerencia: Mapped[str | None] = mapped_column(String(255))
    guardar_equivalencia: Mapped[bool] = mapped_column(Boolean)
    correccion: Mapped[str | None] = mapped_column(String(255))
    nota: Mapped[str | None] = mapped_column(String(255))
    estado: Mapped[str] = mapped_column(String(20))
    corregida_por: Mapped[int | None] = fk("usuario.id")
    corregida_en: Mapped[datetime | None] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint(
            "tipo in ('error','inconsistencia','diferencia_censo','dieta_no_reconocida',"
            "'aviso_nada_via_oral','fuera_del_periodo','seccion_ya_enviada','ya_registrado')",
            name="tipo_valido",
        ),
        CheckConstraint("estado in ('por_corregir','corregida','aceptada')", name="estado_valido"),
    )
