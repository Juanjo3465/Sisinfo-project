"""Tablas de `acceso` [MD 4]: usuarios, roles, permisos, sesiones, recuperación.

Dueño: P1. B1 escribe los modelos y la migración inicial de todo (T7); desde ahí
P1 mantiene este archivo. Tipos y ayuda de FK en `core.tipos`.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, Index, String
from sqlalchemy.dialects.mysql import BINARY, JSON
from sqlalchemy.orm import Mapped, mapped_column

from sgda.core.db import Base
from sgda.core.tipos import IdGrande, IdNormal, InstanteUTC, fk


class Rol(Base):
    __tablename__ = "rol"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(60))
    # En un líder, su rol general; vacío en los generales y en admin_ti.
    rol_base_id: Mapped[int | None] = fk("rol.id")
    es_lider: Mapped[bool] = mapped_column(Boolean)
    descripcion: Mapped[str] = mapped_column(String(255))
    alcance: Mapped[str] = mapped_column(String(120))
    pantalla_inicio: Mapped[str] = mapped_column(String(80))


class Permiso(Base):
    __tablename__ = "permiso"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(60), unique=True)
    accion: Mapped[str] = mapped_column(String(120))
    reservado_lider: Mapped[bool] = mapped_column(Boolean)
    otorgable: Mapped[bool] = mapped_column(Boolean)
    rol_base_permitido: Mapped[str | None] = mapped_column(String(30))


class RolPermiso(Base):
    __tablename__ = "rol_permiso"

    rol_id: Mapped[int] = fk("rol.id", primary_key=True)
    permiso_id: Mapped[int] = fk("permiso.id", primary_key=True)
    alcance: Mapped[str | None] = mapped_column(String(120))


class UsuarioPermiso(Base):
    __tablename__ = "usuario_permiso"

    usuario_id: Mapped[int] = fk("usuario.id", primary_key=True)
    permiso_id: Mapped[int] = fk("permiso.id", primary_key=True)
    otorgado_por: Mapped[int] = fk("usuario.id")
    otorgado_en: Mapped[datetime] = mapped_column(InstanteUTC)


class Usuario(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    usuario: Mapped[str] = mapped_column(String(40), unique=True)
    nombre_completo: Mapped[str] = mapped_column(String(120))
    documento: Mapped[str] = mapped_column(String(20), unique=True)
    correo: Mapped[str] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(20))
    cargo: Mapped[str | None] = mapped_column(String(80))
    rol_id: Mapped[int] = fk("rol.id")
    dependencia: Mapped[str | None] = mapped_column(String(80))
    estado: Mapped[str] = mapped_column(String(20))
    acceso_desde: Mapped[date] = mapped_column(Date)
    acceso_hasta: Mapped[date | None] = mapped_column(Date)
    contrasena_hash: Mapped[str] = mapped_column(String(255))
    contrasena_cambiada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    debe_cambiar_contrasena: Mapped[bool] = mapped_column(Boolean)
    ultimo_ingreso: Mapped[datetime | None] = mapped_column(InstanteUTC)
    creado_por: Mapped[int | None] = fk("usuario.id")
    creado_en: Mapped[datetime] = mapped_column(InstanteUTC)
    version: Mapped[int] = mapped_column(IdNormal, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("estado in ('activo','desactivado')", name="estado_valido"),
        Index("rol_estado", "rol_id", "estado"),
        Index("ultimo_ingreso", "ultimo_ingreso"),
        Index("correo", "correo"),
    )


class Sesion(Base):
    __tablename__ = "sesion"

    id: Mapped[int] = mapped_column(IdGrande, primary_key=True, autoincrement=True)
    token_hash: Mapped[bytes] = mapped_column(BINARY(32), unique=True)
    csrf_hash: Mapped[bytes] = mapped_column(BINARY(32))
    usuario_id: Mapped[int] = fk("usuario.id")
    creada_en: Mapped[datetime] = mapped_column(InstanteUTC)
    ultima_actividad_en: Mapped[datetime] = mapped_column(InstanteUTC)
    vence_en: Mapped[datetime] = mapped_column(InstanteUTC)
    ip: Mapped[str] = mapped_column(String(45))


class CambioUsuario(Base):
    __tablename__ = "cambio_usuario"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = fk("usuario.id")
    en: Mapped[datetime] = mapped_column(InstanteUTC)
    accion: Mapped[str] = mapped_column(String(30))
    detalle: Mapped[dict | None] = mapped_column(JSON)
    motivo: Mapped[str] = mapped_column(String(255))
    realizado_por: Mapped[int] = fk("usuario.id")

    __table_args__ = (
        CheckConstraint(
            "accion in ('creacion','edicion','cambio_de_rol','cambio_de_permisos',"
            "'desactivacion','reactivacion','restablecimiento')",
            name="accion_valida",
        ),
        Index("en", "en"),
    )


class EnlaceRecuperacion(Base):
    __tablename__ = "enlace_recuperacion"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = fk("usuario.id")
    token_hash: Mapped[bytes] = mapped_column(BINARY(32), unique=True)
    creado_en: Mapped[datetime] = mapped_column(InstanteUTC)
    vence_en: Mapped[datetime] = mapped_column(InstanteUTC)
    usado_en: Mapped[datetime | None] = mapped_column(InstanteUTC)


class ContrasenaAnterior(Base):
    __tablename__ = "contrasena_anterior"

    id: Mapped[int] = mapped_column(IdNormal, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = fk("usuario.id")
    contrasena_hash: Mapped[str] = mapped_column(String(255))
    usada_hasta: Mapped[datetime] = mapped_column(InstanteUTC)
