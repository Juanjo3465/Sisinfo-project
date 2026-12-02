"""Consultas SQLAlchemy de `acceso` [LT 5.1], [MD 4]."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from sgda.modulos.acceso.modelos import (
    ContrasenaAnterior,
    Permiso,
    Rol,
    RolPermiso,
    Sesion,
    Usuario,
    UsuarioPermiso,
)


def obtener_usuario_por_id(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def obtener_usuario_por_nombre(db: Session, nombre: str) -> Usuario | None:
    return db.execute(select(Usuario).where(Usuario.usuario == nombre)).scalar_one_or_none()


def obtener_usuario_por_nombre_o_correo(db: Session, identificador: str) -> Usuario | None:
    return db.execute(
        select(Usuario).where(
            or_(Usuario.usuario == identificador, Usuario.correo == identificador)
        )
    ).scalar_one_or_none()


def obtener_rol_por_id(db: Session, rol_id: int) -> Rol | None:
    return db.get(Rol, rol_id)


def obtener_rol_por_codigo(db: Session, codigo: str) -> Rol | None:
    return db.execute(select(Rol).where(Rol.codigo == codigo)).scalar_one_or_none()


def obtener_permisos_usuario(db: Session, rol_id: int, usuario_id: int) -> set[str]:
    del_rol = db.execute(
        select(Permiso.codigo)
        .join(RolPermiso, RolPermiso.permiso_id == Permiso.id)
        .where(RolPermiso.rol_id == rol_id)
    )
    del_usuario = db.execute(
        select(Permiso.codigo)
        .join(UsuarioPermiso, UsuarioPermiso.permiso_id == Permiso.id)
        .where(UsuarioPermiso.usuario_id == usuario_id)
    )
    return {r[0] for r in del_rol} | {r[0] for r in del_usuario}


def catalogo_permisos(db: Session) -> dict[str, Permiso]:
    filas = db.execute(select(Permiso)).scalars().all()
    return {p.codigo: p for p in filas}


def obtener_sesion_por_hash(db: Session, token_hash: bytes) -> Sesion | None:
    return db.execute(select(Sesion).where(Sesion.token_hash == token_hash)).scalar_one_or_none()


def agregar_sesion(db: Session, sesion: Sesion) -> Sesion:
    db.add(sesion)
    return sesion


def eliminar_sesion(db: Session, sesion_id: int) -> None:
    db.execute(delete(Sesion).where(Sesion.id == sesion_id))


def eliminar_sesiones_usuario(
    db: Session, usuario_id: int, *, excepto_sesion_id: int | None = None
) -> None:
    sentencia = delete(Sesion).where(Sesion.usuario_id == usuario_id)
    if excepto_sesion_id is not None:
        sentencia = sentencia.where(Sesion.id != excepto_sesion_id)
    db.execute(sentencia)


def ultimas_contrasenas(db: Session, usuario_id: int, limite: int = 5) -> list[str]:
    filas = db.execute(
        select(ContrasenaAnterior.contrasena_hash)
        .where(ContrasenaAnterior.usuario_id == usuario_id)
        .order_by(ContrasenaAnterior.usada_hasta.desc(), ContrasenaAnterior.id.desc())
        .limit(limite)
    ).scalars()
    return list(filas)


def registrar_contrasena_anterior(
    db: Session,
    usuario_id: int,
    contrasena_hash: str,
    usada_hasta: datetime,
    *,
    mantener: int = 5,
) -> None:
    db.add(
        ContrasenaAnterior(
            usuario_id=usuario_id,
            contrasena_hash=contrasena_hash,
            usada_hasta=usada_hasta,
        )
    )
    db.flush()
    sobrantes = (
        db.execute(
            select(ContrasenaAnterior.id)
            .where(ContrasenaAnterior.usuario_id == usuario_id)
            .order_by(ContrasenaAnterior.usada_hasta.desc(), ContrasenaAnterior.id.desc())
            .offset(mantener)
        )
        .scalars()
        .all()
    )
    if sobrantes:
        db.execute(delete(ContrasenaAnterior).where(ContrasenaAnterior.id.in_(sobrantes)))
