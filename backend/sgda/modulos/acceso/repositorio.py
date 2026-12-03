"""Consultas SQLAlchemy de `acceso` [LT 5.1], [MD 4]."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import Select, and_, delete, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from sgda.modulos.acceso.modelos import (
    CambioUsuario,
    ContrasenaAnterior,
    EnlaceRecuperacion,
    Permiso,
    Rol,
    RolPermiso,
    Sesion,
    Usuario,
    UsuarioPermiso,
)


def obtener_usuario_por_id(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def obtener_usuarios_por_ids(db: Session, usuario_ids: Iterable[int]) -> dict[int, Usuario]:
    ids = list(set(usuario_ids))
    if not ids:
        return {}
    usuarios = db.execute(select(Usuario).where(Usuario.id.in_(ids))).scalars().all()
    return {u.id: u for u in usuarios}


def obtener_usuario_por_id_bloqueado(db: Session, usuario_id: int) -> Usuario | None:
    return db.execute(
        select(Usuario).where(Usuario.id == usuario_id).with_for_update()
    ).scalar_one_or_none()


def obtener_usuario_por_nombre(db: Session, nombre: str) -> Usuario | None:
    return db.execute(select(Usuario).where(Usuario.usuario == nombre)).scalar_one_or_none()


def obtener_usuario_por_nombre_o_correo(db: Session, identificador: str) -> Usuario | None:
    por_usuario = obtener_usuario_por_nombre(db, identificador)
    if por_usuario is not None:
        return por_usuario
    # `correo` no es UNIQUE: solo se toma cuando hay exactamente una cuenta activa.
    por_correo = (
        db.execute(
            select(Usuario)
            .where(Usuario.correo == identificador, Usuario.estado == "activo")
            .order_by(Usuario.id.asc())
            .limit(2)
        )
        .scalars()
        .all()
    )
    return por_correo[0] if len(por_correo) == 1 else None


def obtener_rol_por_id(db: Session, rol_id: int) -> Rol | None:
    return db.get(Rol, rol_id)


def obtener_roles_por_ids(db: Session, rol_ids: Iterable[int]) -> dict[int, Rol]:
    ids = list(set(rol_ids))
    if not ids:
        return {}
    roles = db.execute(select(Rol).where(Rol.id.in_(ids))).scalars().all()
    return {r.id: r for r in roles}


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
) -> None:
    # Nunca se hace DELETE sobre `contrasena_anterior` [guía P1 #12];
    # `ultimas_contrasenas(..., limite=5)` acota la lectura a las últimas 5.
    db.add(
        ContrasenaAnterior(
            usuario_id=usuario_id,
            contrasena_hash=contrasena_hash,
            usada_hasta=usada_hasta,
        )
    )
    db.flush()


def crear_enlace_recuperacion(
    db: Session,
    usuario_id: int,
    token_hash: bytes,
    creado_en: datetime,
    vence_en: datetime,
) -> EnlaceRecuperacion:
    enlace = EnlaceRecuperacion(
        usuario_id=usuario_id,
        token_hash=token_hash,
        creado_en=creado_en,
        vence_en=vence_en,
        usado_en=None,
    )
    db.add(enlace)
    db.flush()
    return enlace


def invalidar_enlaces_activos_usuario(db: Session, usuario_id: int, momento: datetime) -> None:
    db.execute(
        update(EnlaceRecuperacion)
        .where(
            EnlaceRecuperacion.usuario_id == usuario_id,
            EnlaceRecuperacion.usado_en.is_(None),
        )
        .values(usado_en=momento)
    )


def obtener_enlace_por_hash_bloqueado(db: Session, token_hash: bytes) -> EnlaceRecuperacion | None:
    return db.execute(
        select(EnlaceRecuperacion)
        .where(EnlaceRecuperacion.token_hash == token_hash)
        .with_for_update()
    ).scalar_one_or_none()


def obtener_usuario_por_documento(db: Session, documento: str) -> Usuario | None:
    return db.execute(select(Usuario).where(Usuario.documento == documento)).scalar_one_or_none()


def obtener_roles_por_familia(db: Session, codigo_base: str) -> list[Rol]:
    base = obtener_rol_por_codigo(db, codigo_base)
    if base is None:
        return []
    return list(
        db.execute(select(Rol).where(or_(Rol.id == base.id, Rol.rol_base_id == base.id)))
        .scalars()
        .all()
    )


def consulta_usuarios(
    *,
    rol_ids_permitidos: list[int] | None = None,
    rol_id_filtro: int | None = None,
    estado: str | None = None,
    q: str | None = None,
    corte_inactividad: datetime | None = None,
) -> Select:
    sentencia = select(Usuario).where(Usuario.usuario != "sistema")
    if rol_ids_permitidos is not None:
        sentencia = sentencia.where(Usuario.rol_id.in_(rol_ids_permitidos))
    if rol_id_filtro is not None:
        sentencia = sentencia.where(Usuario.rol_id == rol_id_filtro)
    if estado is not None:
        sentencia = sentencia.where(Usuario.estado == estado)
    if q:
        patron = f"%{q.strip()}%"
        sentencia = sentencia.where(
            or_(Usuario.nombre_completo.ilike(patron), Usuario.usuario.ilike(patron))
        )
    if corte_inactividad is not None:
        sentencia = sentencia.where(
            or_(
                and_(
                    Usuario.ultimo_ingreso.is_(None),
                    Usuario.creado_en < corte_inactividad,
                ),
                Usuario.ultimo_ingreso < corte_inactividad,
            )
        )
    return sentencia.order_by(Usuario.nombre_completo.asc(), Usuario.id.asc())


def obtener_permisos_rol(db: Session, rol_id: int) -> list[str]:
    filas = db.execute(
        select(Permiso.codigo)
        .join(RolPermiso, RolPermiso.permiso_id == Permiso.id)
        .where(RolPermiso.rol_id == rol_id)
        .order_by(Permiso.codigo.asc())
    ).scalars()
    return list(filas)


def obtener_permisos_extra_usuario(db: Session, usuario_id: int) -> list[str]:
    filas = db.execute(
        select(Permiso.codigo)
        .join(UsuarioPermiso, UsuarioPermiso.permiso_id == Permiso.id)
        .where(UsuarioPermiso.usuario_id == usuario_id)
        .order_by(Permiso.codigo.asc())
    ).scalars()
    return list(filas)


def asignar_permisos_extra(
    db: Session,
    usuario_id: int,
    permiso_ids: list[int],
    otorgado_por: int,
    otorgado_en: datetime,
) -> None:
    for pid in permiso_ids:
        db.add(
            UsuarioPermiso(
                usuario_id=usuario_id,
                permiso_id=pid,
                otorgado_por=otorgado_por,
                otorgado_en=otorgado_en,
            )
        )


def reemplazar_permisos_extra(
    db: Session,
    usuario_id: int,
    permiso_ids: list[int],
    otorgado_por: int,
    otorgado_en: datetime,
) -> None:
    db.execute(delete(UsuarioPermiso).where(UsuarioPermiso.usuario_id == usuario_id))
    asignar_permisos_extra(db, usuario_id, permiso_ids, otorgado_por, otorgado_en)


def registrar_cambio_usuario(
    db: Session,
    *,
    usuario_id: int,
    en: datetime,
    accion: str,
    detalle: dict | None,
    motivo: str,
    realizado_por: int,
) -> CambioUsuario:
    cambio = CambioUsuario(
        usuario_id=usuario_id,
        en=en,
        accion=accion,
        detalle=detalle,
        motivo=motivo,
        realizado_por=realizado_por,
    )
    db.add(cambio)
    db.flush()
    return cambio


def ultimos_cambios_usuario(db: Session, usuario_id: int, limite: int = 10) -> list[CambioUsuario]:
    return list(
        db.execute(
            select(CambioUsuario)
            .where(CambioUsuario.usuario_id == usuario_id)
            .order_by(CambioUsuario.en.desc(), CambioUsuario.id.desc())
            .limit(limite)
        )
        .scalars()
        .all()
    )


def consulta_cambios_usuarios(
    *,
    inicio_utc: datetime,
    fin_utc: datetime,
    accion: str | None = None,
    q: str | None = None,
) -> Select:
    afectado = aliased(Usuario)
    sentencia = (
        select(CambioUsuario)
        .join(afectado, afectado.id == CambioUsuario.usuario_id)
        .where(CambioUsuario.en >= inicio_utc, CambioUsuario.en < fin_utc)
    )
    if accion is not None:
        sentencia = sentencia.where(CambioUsuario.accion == accion)
    if q:
        patron = f"%{q.strip()}%"
        sentencia = sentencia.where(
            or_(
                afectado.usuario.ilike(patron),
                afectado.nombre_completo.ilike(patron),
                CambioUsuario.motivo.ilike(patron),
            )
        )
    return sentencia.order_by(CambioUsuario.en.desc(), CambioUsuario.id.desc())


def listar_roles(db: Session) -> list[Rol]:
    return list(db.execute(select(Rol).order_by(Rol.id.asc())).scalars().all())


def conteo_usuarios_activos_por_rol(db: Session) -> dict[int, int]:
    filas = db.execute(
        select(Usuario.rol_id, func.count(Usuario.id))
        .where(Usuario.estado == "activo", Usuario.usuario != "sistema")
        .group_by(Usuario.rol_id)
    ).all()
    return {rol_id: int(total) for rol_id, total in filas}


def contar_usuarios_por_estado(db: Session, estado: str) -> int:
    return int(
        db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.estado == estado, Usuario.usuario != "sistema"
            )
        )
        or 0
    )


def contar_usuarios_sin_actividad(db: Session, corte_inactividad: datetime) -> int:
    return int(
        db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.estado == "activo",
                Usuario.usuario != "sistema",
                or_(
                    and_(
                        Usuario.ultimo_ingreso.is_(None),
                        Usuario.creado_en < corte_inactividad,
                    ),
                    Usuario.ultimo_ingreso < corte_inactividad,
                ),
            )
        )
        or 0
    )


def ultimos_cambios_globales(db: Session, limite: int = 5) -> list[CambioUsuario]:
    return list(
        db.execute(
            select(CambioUsuario)
            .order_by(CambioUsuario.en.desc(), CambioUsuario.id.desc())
            .limit(limite)
        )
        .scalars()
        .all()
    )


def permisos_detallados_por_rol(db: Session) -> dict[int, list[dict]]:
    filas = db.execute(
        select(RolPermiso.rol_id, Permiso, RolPermiso.alcance)
        .join(Permiso, RolPermiso.permiso_id == Permiso.id)
        .order_by(RolPermiso.rol_id.asc(), Permiso.codigo.asc())
    ).all()
    agrupados: dict[int, list[dict]] = {}
    for rol_id, permiso, alcance in filas:
        agrupados.setdefault(rol_id, []).append(
            {
                "codigo": permiso.codigo,
                "accion": permiso.accion,
                "reservado_lider": permiso.reservado_lider,
                "alcance": alcance,
            }
        )
    return agrupados


def permisos_detallados_de_rol(db: Session, rol_id: int) -> list[dict]:
    filas = db.execute(
        select(Permiso, RolPermiso.alcance)
        .join(RolPermiso, RolPermiso.permiso_id == Permiso.id)
        .where(RolPermiso.rol_id == rol_id)
        .order_by(Permiso.codigo.asc())
    ).all()
    return [
        {
            "codigo": permiso.codigo,
            "accion": permiso.accion,
            "reservado_lider": permiso.reservado_lider,
            "alcance": alcance,
        }
        for permiso, alcance in filas
    ]


def usuarios_activos_de_rol(db: Session, rol_id: int) -> list[Usuario]:
    return list(
        db.execute(
            select(Usuario)
            .where(
                Usuario.rol_id == rol_id,
                Usuario.estado == "activo",
                Usuario.usuario != "sistema",
            )
            .order_by(Usuario.nombre_completo.asc(), Usuario.id.asc())
        )
        .scalars()
        .all()
    )
