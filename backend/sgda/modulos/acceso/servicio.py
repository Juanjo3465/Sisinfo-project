"""Servicio de `acceso`: sesión mínima, ingreso y /auth/me [API 3], [D1].

B1 deja lo mínimo (D1); P1 lo extiende (recuperación, Mi cuenta, usuarios). No
importa `auditoria` (mismo nivel): los eventos de seguridad pasan por el hook de
`core.seguridad`.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import Codigos, ErrorDominio
from sgda.core.seguridad import INGRESO_FALLIDO as _INGRESO_FALLIDO
from sgda.core.seguridad import (
    UsuarioActual,
    hash_contrasena,
    hash_token,
    necesita_rehash,
    notificar_evento_seguridad,
    registrar_resolutor_sesion,
    verificar,
)
from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Sesion, Usuario, UsuarioPermiso

# Hash de referencia para igualar el tiempo cuando el usuario no existe (evita
# distinguir "usuario inexistente" de "contraseña incorrecta" por el tiempo).
_HASH_FALSO = hash_contrasena("referencia-de-tiempo")

VENCIMIENTO_MAX = timedelta(hours=12)


class CredencialesInvalidas(ErrorDominio):
    http = 401
    codigo = Codigos.CREDENCIALES_INVALIDAS

    def __init__(self) -> None:
        super().__init__("Usuario o contraseña incorrectos.")


class CuentaDesactivada(ErrorDominio):
    http = 403
    codigo = Codigos.CUENTA_DESACTIVADA

    def __init__(self) -> None:
        super().__init__("La cuenta está desactivada o fuera de su vigencia de acceso.")


def _permisos(db: Session, rol_id: int, usuario_id: int) -> set[str]:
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


def _acceso_vigente(usuario: Usuario, hoy) -> bool:
    if usuario.estado != "activo" or usuario.acceso_desde > hoy:
        return False
    return usuario.acceso_hasta is None or usuario.acceso_hasta >= hoy


def _como_usuario_actual(db: Session, usuario: Usuario, sesion: Sesion) -> UsuarioActual:
    rol = db.get(Rol, usuario.rol_id)
    rol_base = db.get(Rol, rol.rol_base_id) if rol.rol_base_id else None
    return UsuarioActual(
        id=usuario.id,
        usuario=usuario.usuario,
        nombre=usuario.nombre_completo,
        rol=rol.codigo,
        rol_base=rol_base.codigo if rol_base else None,
        es_lider=rol.es_lider,
        permisos=frozenset(_permisos(db, usuario.rol_id, usuario.id)),
        sesion_id=sesion.id,
        pantalla_inicio=rol.pantalla_inicio,
        debe_cambiar_contrasena=usuario.debe_cambiar_contrasena,
        csrf_hash=sesion.csrf_hash,
    )


def resolver_sesion(db: Session, token_hash: bytes, ahora) -> UsuarioActual | None:
    """Busca la sesión por su hash y la valida (12 h, inactividad, cuenta vigente).
    Actualiza `ultima_actividad_en` solo si pasó más de un minuto."""
    momento = ahora.replace(tzinfo=None)  # UTC sin zona, como en la base
    sesion = db.execute(select(Sesion).where(Sesion.token_hash == token_hash)).scalar_one_or_none()
    if sesion is None or sesion.vence_en <= momento:
        return None
    inactividad = valor(db, Parametros.SESION_INACTIVIDAD_MIN)
    if sesion.ultima_actividad_en + timedelta(minutes=inactividad) <= momento:
        return None
    usuario = db.get(Usuario, sesion.usuario_id)
    if usuario is None or not _acceso_vigente(usuario, fecha_local(ahora)):
        return None
    if sesion.ultima_actividad_en + timedelta(minutes=1) <= momento:
        sesion.ultima_actividad_en = momento
    return _como_usuario_actual(db, usuario, sesion)


def crear_sesion(db: Session, usuario_id: int, ip: str) -> tuple[str, str]:
    """Crea una sesión nueva (32 bytes aleatorios para sesión y CSRF); guarda solo
    los hashes y devuelve los valores para las cookies."""
    sesion_valor = secrets.token_urlsafe(32)
    csrf_valor = secrets.token_urlsafe(32)
    momento = ahora_utc().replace(tzinfo=None)
    db.add(
        Sesion(
            token_hash=hash_token(sesion_valor),
            csrf_hash=hash_token(csrf_valor),
            usuario_id=usuario_id,
            creada_en=momento,
            ultima_actividad_en=momento,
            vence_en=momento + VENCIMIENTO_MAX,
            ip=ip,
        )
    )
    return sesion_valor, csrf_valor


def autenticar(db: Session, nombre: str, clave: str, ip: str) -> tuple[Usuario, str, str]:
    """Ingreso mínimo [API 3]: mismo 401 para usuario o contraseña; 403 si la cuenta
    no está vigente; ingreso fallido a la bitácora; rehash si cambiaron los
    parámetros. Devuelve (usuario, valor_sesion, valor_csrf)."""
    usuario = db.execute(select(Usuario).where(Usuario.usuario == nombre)).scalar_one_or_none()
    if usuario is None:
        verificar(_HASH_FALSO, clave)  # iguala el tiempo
        # Sin usuario_id ni el texto escrito (podría ser una contraseña): solo IP.
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    if not verificar(usuario.contrasena_hash, clave):
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    if not _acceso_vigente(usuario, fecha_local(ahora_utc())):
        raise CuentaDesactivada()
    if necesita_rehash(usuario.contrasena_hash):
        usuario.contrasena_hash = hash_contrasena(clave)
    usuario.ultimo_ingreso = ahora_utc().replace(tzinfo=None)
    sesion_valor, csrf_valor = crear_sesion(db, usuario.id, ip)
    return usuario, sesion_valor, csrf_valor


def cerrar_sesion(db: Session, sesion_id: int) -> None:
    # `sesion` es tabla técnica: se puede borrar (salir la elimina de inmediato).
    db.execute(delete(Sesion).where(Sesion.id == sesion_id))


def datos_me(usuario: UsuarioActual) -> dict:
    """Formato de GET /auth/me [API 3] + pantalla_inicio para el menú de F1.
    Incluye `debe_cambiar_contrasena` (D1, aditivo) para que F1/P1 sepan si deben
    enviar al cambio de contraseña sin pedir otro endpoint."""
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre": usuario.nombre,
        "rol": usuario.rol,
        "rol_base": usuario.rol_base,
        "es_lider": usuario.es_lider,
        "permisos": sorted(usuario.permisos),
        "pantalla_inicio": usuario.pantalla_inicio,
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
    }


# `acceso` registra su resolutor en `core.seguridad` al importarse (regla 4).
registrar_resolutor_sesion(resolver_sesion)


def nombres_de_usuarios(db: Session, ids: Iterable[int]) -> dict[int, str]:
    """Nombre completo de cada usuario, por id, para mostrar «quién» en listas de otros
    módulos. Los ids que no existen no aparecen."""
    ids = set(ids)
    if not ids:
        return {}
    filas = db.execute(select(Usuario.id, Usuario.nombre_completo).where(Usuario.id.in_(ids))).all()
    return {fila[0]: fila[1] for fila in filas}


def ids_de_usuarios_por_nombre(db: Session, prefijo: str, limite: int = 200) -> list[int]:
    """Ids de usuarios cuyo nombre completo empieza por `prefijo` (para el filtro `q` de
    listas de otros módulos)."""
    patron = prefijo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return list(
        db.scalars(
            select(Usuario.id)
            .where(Usuario.nombre_completo.like(patron, escape="\\"))
            .limit(limite)
        )
    )
