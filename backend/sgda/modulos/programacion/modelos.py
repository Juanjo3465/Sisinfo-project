"""Tablas de `programacion` [MD 7]: lugares, prioridad, pacientes, censo,
versiones, dietas y observaciones. Dueño: P3. Tipos y FK en `core.tipos`.

Varias FK apuntan a tablas de otros grupos aún no definidos (`fila_carga`,
`peticion_extra`, `envio`, `carga`): se declaran por texto; la creación real va en
la migración única final (grupo 9).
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
)
from sqlalchemy.dialects.mysql import JSON, SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class Area(Base):
    __tablename__ = "area"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(60))


class Servicio(Base):
    __tablename__ = "servicio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    area_id: Mapped[int] = fk("area.id")
    piso: Mapped[int] = mapped_column(SMALLINT)
    nombre: Mapped[str] = mapped_column(String(60))

    __table_args__ = (UniqueConstraint("area_id", "piso", name="area_piso"),)


class CriterioPrioridad(Base):
    __tablename__ = "criterio_prioridad"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(60))
    tipo: Mapped[str] = mapped_column(String(20))
    edad_menor_que: Mapped[int | None] = mapped_column(SMALLINT)
    edad_desde: Mapped[int | None] = mapped_column(SMALLINT)
    patron_nombre: Mapped[str | None] = mapped_column(String(60))
    orden: Mapped[int] = mapped_column(IdNormal, unique=True)
    activo: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (CheckConstraint("tipo in ('edad','seccion')", name="tipo_valido"),)


class Seccion(Base):
    __tablename__ = "seccion"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    servicio_id: Mapped[int] = fk("servicio.id")
    codigo: Mapped[str] = mapped_column(String(10), unique=True)
    nombre: Mapped[str] = mapped_column(String(80))
    nombre_normalizado: Mapped[str] = mapped_column(
        String(80), Computed("lower(nombre)", persisted=True)
    )
    criterio_prioridad_id: Mapped[int | None] = fk("criterio_prioridad.id")
    asignada_a_mano: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class CambioPrioridad(Base):
    __tablename__ = "cambio_prioridad"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    usuario_id: Mapped[int] = fk("usuario.id")
    detalle: Mapped[dict | None] = mapped_column(JSON)
    motivo: Mapped[str] = mapped_column(String(255))


class Cama(Base):
    __tablename__ = "cama"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    seccion_id: Mapped[int] = fk("seccion.id")
    codigo: Mapped[str] = mapped_column(String(12))

    __table_args__ = (UniqueConstraint("seccion_id", "codigo", name="seccion_codigo"),)


class Especialidad(Base):
    __tablename__ = "especialidad"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120))
    nombre_normalizado: Mapped[str] = mapped_column(
        String(120), Computed("lower(nombre)", persisted=True), unique=True
    )


class AreaServicio(Base):
    __tablename__ = "area_servicio"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(120))
    nombre_normalizado: Mapped[str] = mapped_column(
        String(120), Computed("lower(nombre)", persisted=True), unique=True
    )


class EquivalenciaTexto(Base):
    __tablename__ = "equivalencia_texto"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(String(20))
    texto_normalizado: Mapped[str] = mapped_column(String(255))
    texto_ejemplo: Mapped[str] = mapped_column(String(255))
    menu_dieta_id: Mapped[int | None] = fk("menu_dieta.id")
    franja_id: Mapped[int | None] = fk("franja.id")
    activa: Mapped[bool] = mapped_column(Boolean)
    creada_por: Mapped[int] = fk("usuario.id")
    creada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("tipo in ('dieta','derivacion','adicional','franja')", name="tipo_valido"),
        UniqueConstraint("tipo", "texto_normalizado", name="tipo_texto"),
    )


class Paciente(Base):
    __tablename__ = "paciente"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    historia_clinica: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    edad: Mapped[int | None] = mapped_column(SMALLINT)


class RegistroCenso(Base):
    __tablename__ = "registro_censo"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    fila_carga_id: Mapped[int] = fk("fila_carga.id", grande=True)
    fecha: Mapped[date] = mapped_column(Date)
    paciente_id: Mapped[int] = fk("paciente.id", grande=True)
    seccion_id: Mapped[int] = fk("seccion.id")
    cama_id: Mapped[int | None] = fk("cama.id")
    edad: Mapped[int | None] = mapped_column(SMALLINT)
    numero_ingreso: Mapped[str] = mapped_column(String(20))
    fecha_ingreso: Mapped[datetime | None] = mapped_column(InstanteUTC)
    especialidad_id: Mapped[int | None] = fk("especialidad.id")
    generado_en: Mapped[datetime] = mapped_column(InstanteUTC)
    evento: Mapped[str] = mapped_column(String(20))
    hora_evento: Mapped[datetime | None] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint(
            "evento in ('ingreso','alta','traslado','sin_cambios')", name="evento_valido"
        ),
        Index("fecha_seccion", "fecha", "seccion_id"),
        Index("paciente_fecha", "paciente_id", "fecha"),
        Index("generado", "generado_en"),
    )


class VersionProgramacion(Base):
    __tablename__ = "version_programacion"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int] = fk("franja.id")
    numero: Mapped[int] = mapped_column(IdNormal)
    estado: Mapped[str] = mapped_column(String(20))
    tardia: Mapped[bool] = mapped_column(Boolean)
    version_anterior_id: Mapped[int | None] = fk("version_programacion.id")
    publicada_por: Mapped[int | None] = fk("usuario.id")
    publicada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    definitiva_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    retirada_por: Mapped[int | None] = fk("usuario.id")
    retirada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    motivo_retiro: Mapped[str | None] = mapped_column(String(255))
    vista_por_cocina_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint(
            "estado in ('borrador','vigente','definitiva','reemplazada','retirada')",
            name="estado_valido",
        ),
        UniqueConstraint("fecha", "franja_id", "numero", name="fecha_franja_numero"),
        Index("fecha_franja_estado", "fecha", "franja_id", "estado"),
    )


class VersionCarga(Base):
    __tablename__ = "version_carga"

    version_id: Mapped[int] = fk("version_programacion.id", primary_key=True)
    carga_id: Mapped[int] = fk("carga.id", primary_key=True)


class DietaProgramada(Base):
    __tablename__ = "dieta_programada"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    version_id: Mapped[int] = fk("version_programacion.id")
    fecha: Mapped[date] = mapped_column(Date)
    franja_id: Mapped[int] = fk("franja.id")
    paciente_id: Mapped[int] = fk("paciente.id", grande=True)
    registro: Mapped[int] = mapped_column(SMALLINT)
    dietas_reconocidas: Mapped[dict | None] = mapped_column(JSON)
    servicio_id: Mapped[int] = fk("servicio.id")
    seccion_id: Mapped[int] = fk("seccion.id")
    cama_id: Mapped[int | None] = fk("cama.id")
    menu_dieta_id: Mapped[int | None] = fk("menu_dieta.id")
    dieta_texto: Mapped[str | None] = mapped_column(String(255))
    sin_dieta: Mapped[bool] = mapped_column(Boolean)
    observaciones: Mapped[str | None] = mapped_column(Text)
    restricciones: Mapped[str | None] = mapped_column(Text)
    ordenada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    area_servicio_id: Mapped[int | None] = fk("area_servicio.id")
    numero_ingreso: Mapped[str | None] = mapped_column(String(20))
    especialidad_id: Mapped[int | None] = fk("especialidad.id")
    prioridad_orden: Mapped[int | None] = mapped_column(SMALLINT)
    criterio_prioridad_id: Mapped[int | None] = fk("criterio_prioridad.id")
    cambio: Mapped[str] = mapped_column(String(20))
    dieta_anterior_id: Mapped[int | None] = fk("menu_dieta.id")
    estado: Mapped[str] = mapped_column(String(20))
    reemplazada_por_peticion_id: Mapped[int | None] = fk("peticion_extra.id", grande=True)
    cancelada_por: Mapped[int | None] = fk("usuario.id")
    cancelada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    motivo_cancelacion: Mapped[str | None] = mapped_column(Text)
    envio_id: Mapped[int | None] = fk("envio.id")
    marcada_por: Mapped[int | None] = fk("usuario.id")
    marcada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    justificacion: Mapped[str | None] = mapped_column(Text)
    fila_carga_id: Mapped[int | None] = fk("fila_carga.id", grande=True)

    __table_args__ = (
        CheckConstraint(
            "cambio in ('ingreso','alta','cambio','sin_cambios')", name="cambio_valido"
        ),
        CheckConstraint(
            "estado in ('programada','reemplazada','cancelada','enviada',"
            "'no_elaborada','no_entregada')",
            name="estado_valido",
        ),
        UniqueConstraint("version_id", "paciente_id", "registro", name="version_paciente_registro"),
        Index("servicio_fecha", "servicio_id", "fecha"),
        Index("seccion_fecha_franja", "seccion_id", "fecha", "franja_id"),
        Index("fecha_franja_estado", "fecha", "franja_id", "estado"),
        Index("paciente_fecha", "paciente_id", "fecha"),
        Index("envio", "envio_id"),
    )


class ObservacionDieta(Base):
    __tablename__ = "observacion_dieta"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    dieta_programada_id: Mapped[int] = fk("dieta_programada.id", grande=True)
    menu_dieta_id: Mapped[int] = fk("menu_dieta.id")
    cantidad: Mapped[int] = mapped_column(IdNormal)
    texto_origen: Mapped[str] = mapped_column(String(255))
    estado: Mapped[str] = mapped_column(String(20))
    cancelada_por_peticion_id: Mapped[int | None] = fk("peticion_extra.id", grande=True)
    envio_id: Mapped[int | None] = fk("envio.id")
    marcada_por: Mapped[int | None] = fk("usuario.id")
    marcada_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    justificacion: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(
            "estado in ('programada','cancelada','enviada','no_elaborada','no_entregada')",
            name="estado_valido",
        ),
    )
