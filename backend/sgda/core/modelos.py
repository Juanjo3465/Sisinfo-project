"""Tablas de `core` [MD 14]: parámetros, idempotencia, trabajos, eventos, latido
y tareas programadas. Convenciones en [MD 1]; tipos en `core.tipos`.

Alto volumen (BIGINT UNSIGNED): `trabajo`, `evento_pendiente`. Las demás, INT
UNSIGNED. Instantes en UTC `DATETIME(6)` terminados en `_en`. Las marcas de tiempo
las pone el servicio con `core.tiempo.ahora_utc` (no hay `server_default`).
"""

from __future__ import annotations

from datetime import datetime, time

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import JSON, SMALLINT
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class ParametroSistema(Base):
    __tablename__ = "parametro_sistema"

    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(String(255))
    tipo: Mapped[str] = mapped_column(String(20))
    permiso_edicion: Mapped[str] = mapped_column(String(60))
    editado_por: Mapped[int | None] = fk("usuario.id")
    editado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    # version para el control de concurrencia optimista del PATCH (decisión D2).
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (CheckConstraint("tipo in ('entero','texto')", name="tipo_valido"),)


class ClaveIdempotencia(Base):
    __tablename__ = "clave_idempotencia"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = fk("usuario.id", nullable=False)
    clave: Mapped[str] = mapped_column(String(80), nullable=False)
    ruta: Mapped[str] = mapped_column(String(255), nullable=False)
    # Huella SHA-256 (hex) del cuerpo: misma clave con otro cuerpo se trata como D7.
    huella: Mapped[str | None] = mapped_column(String(64))
    estado_http: Mapped[int | None] = mapped_column(SMALLINT(unsigned=True))
    respuesta: Mapped[dict | None] = mapped_column(JSON)
    creada_en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)

    __table_args__ = (UniqueConstraint("usuario_id", "clave", name="usuario_clave"),)


class Trabajo(Base):
    __tablename__ = "trabajo"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    datos: Mapped[dict | None] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default="pendiente")
    intentos: Mapped[int] = mapped_column(IdNormal, nullable=False, default=0)
    max_intentos: Mapped[int] = mapped_column(IdNormal, nullable=False, default=5)
    disponible_desde: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    tomado_por: Mapped[str | None] = mapped_column(String(100))
    vence_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    punto_control: Mapped[dict | None] = mapped_column(JSON)
    avance_hechas: Mapped[int | None] = mapped_column(IdNormal)
    avance_total: Mapped[int | None] = mapped_column(IdNormal)
    resultado: Mapped[dict | None] = mapped_column(JSON)
    ultimo_error: Mapped[str | None] = mapped_column(Text)
    creado_por: Mapped[int | None] = fk("usuario.id")
    creado_en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    terminado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint(
            "estado in ('pendiente','en_proceso','terminado','fallido')",
            name="estado_valido",
        ),
        # Índice de la consulta de «tomar» (estado + disponible_desde) para que
        # SKIP LOCKED no recorra media tabla [guía B1 T12].
        Index("estado_disponible", "estado", "disponible_desde"),
    )


class EventoPendiente(Base):
    __tablename__ = "evento_pendiente"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(60), nullable=False)
    datos: Mapped[dict | None] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(30), nullable=False, default="pendiente")
    intentos: Mapped[int] = mapped_column(IdNormal, nullable=False, default=0)
    # Manejadores que ya terminaron este evento (un evento, varios manejadores): un
    # reintento corre solo los que faltan, sin repetir los ya hechos [guía B1 T11].
    manejadores_hechos: Mapped[list | None] = mapped_column(JSON)
    disponible_desde: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    tomado_por: Mapped[str | None] = mapped_column(String(100))
    vence_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
    creado_en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    procesado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)

    __table_args__ = (
        CheckConstraint(
            "estado in ('pendiente','en_proceso','terminado','fallido')",
            name="estado_valido",
        ),
        # Índice de la consulta de «reclamar» (estado + disponible_desde) [T12].
        Index("estado_disponible", "estado", "disponible_desde"),
    )


class LatidoTrabajador(Base):
    __tablename__ = "latido_trabajador"

    trabajador: Mapped[str] = mapped_column(String(100), primary_key=True)
    ultimo_latido_en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    version_codigo: Mapped[str | None] = mapped_column(String(60))


class TareaProgramada(Base):
    __tablename__ = "tarea_programada"

    nombre: Mapped[str] = mapped_column(String(60), primary_key=True)
    cada: Mapped[str] = mapped_column(String(30), nullable=False)
    hora: Mapped[time | None] = mapped_column()
    proxima_en: Mapped[datetime] = mapped_column(InstanteUTC, nullable=False)
    ultima_en: Mapped[datetime | None] = mapped_column(InstanteUTC)
