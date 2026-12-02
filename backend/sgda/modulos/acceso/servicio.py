"""Servicio de `acceso`: sesión, ingreso y /auth/me [API 3], [D1], [guía P1].

No importa `auditoria` (mismo nivel): los eventos de seguridad pasan por el hook de
`core.seguridad` y la bitácora por `core.bitacora`.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from sgda.core import bitacora, eventos
from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.eventos import Evento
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
from sgda.modulos.acceso import dominio, repositorio
from sgda.modulos.acceso.dominio import (
    MAX_CONTRASENAS_ANTERIORES,
    MINUTOS_VIGENCIA_ENLACE,
    SESIONES_CONCURRENTES,
    VENCIMIENTO_MAX_SESION,
    CredencialesInvalidas,
    CuentaDesactivada,
    EnlaceVencido,
)
from sgda.modulos.acceso.modelos import Sesion, Usuario

# Hash de referencia para igualar el tiempo cuando el usuario no existe (evita
# distinguir "usuario inexistente" de "contraseña incorrecta" por el tiempo).
_HASH_FALSO = hash_contrasena("referencia-de-tiempo")

VENCIMIENTO_MAX = VENCIMIENTO_MAX_SESION

__all__ = [
    "CredencialesInvalidas",
    "CuentaDesactivada",
    "VENCIMIENTO_MAX",
    "actualizar_cuenta",
    "autenticar",
    "cambiar_contrasena_propia",
    "cerrar_sesion",
    "crear_sesion",
    "datos_me",
    "obtener_cuenta",
    "resolver_sesion",
    "restablecer_contrasena",
    "solicitar_recuperacion",
]

# Buffer en memoria (enlace_id -> token en claro) para que el manejador de correo
# en desarrollo/CI (D1) arme el enlace sin guardar el token en evento_pendiente ni logs.
_tokens_enlace_pendientes: dict[int, str] = {}


def consumir_token_enlace_pendiente(enlace_id: int) -> str | None:
    return _tokens_enlace_pendientes.pop(enlace_id, None)


def _como_usuario_actual(db: Session, usuario: Usuario, sesion: Sesion) -> UsuarioActual:
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    rol_base = repositorio.obtener_rol_por_id(db, rol.rol_base_id) if rol.rol_base_id else None
    permisos = repositorio.obtener_permisos_usuario(db, usuario.rol_id, usuario.id)
    return UsuarioActual(
        id=usuario.id,
        usuario=usuario.usuario,
        nombre=usuario.nombre_completo,
        rol=rol.codigo,
        rol_base=rol_base.codigo if rol_base else None,
        es_lider=rol.es_lider,
        permisos=frozenset(permisos),
        sesion_id=sesion.id,
        pantalla_inicio=rol.pantalla_inicio,
        debe_cambiar_contrasena=usuario.debe_cambiar_contrasena,
        csrf_hash=sesion.csrf_hash,
    )


def resolver_sesion(db: Session, token_hash: bytes, ahora) -> UsuarioActual | None:
    """Busca la sesión por su hash y la valida (12 h, inactividad, cuenta vigente).
    Actualiza `ultima_actividad_en` solo si pasó más de un minuto."""
    momento = ahora.replace(tzinfo=None)  # UTC sin zona, como en la base
    sesion = repositorio.obtener_sesion_por_hash(db, token_hash)
    if sesion is None or sesion.vence_en <= momento:
        return None
    inactividad = valor(db, Parametros.SESION_INACTIVIDAD_MIN)
    if sesion.ultima_actividad_en + timedelta(minutes=inactividad) <= momento:
        return None
    usuario = repositorio.obtener_usuario_por_id(db, sesion.usuario_id)
    if usuario is None or not dominio.esta_en_vigencia(usuario, fecha_local(ahora)):
        return None
    if sesion.ultima_actividad_en + timedelta(minutes=1) <= momento:
        sesion.ultima_actividad_en = momento
    return _como_usuario_actual(db, usuario, sesion)


def crear_sesion(db: Session, usuario_id: int, ip: str) -> tuple[str, str]:
    """Crea una sesión nueva (32 bytes aleatorios para sesión y CSRF); guarda solo
    los hashes y devuelve los valores para las cookies [SUP S-39]."""
    if not SESIONES_CONCURRENTES:
        repositorio.eliminar_sesiones_usuario(db, usuario_id)
    sesion_valor = secrets.token_urlsafe(32)
    csrf_valor = secrets.token_urlsafe(32)
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.agregar_sesion(
        db,
        Sesion(
            token_hash=hash_token(sesion_valor),
            csrf_hash=hash_token(csrf_valor),
            usuario_id=usuario_id,
            creada_en=momento,
            ultima_actividad_en=momento,
            vence_en=momento + VENCIMIENTO_MAX,
            ip=ip,
        ),
    )
    return sesion_valor, csrf_valor


def autenticar(db: Session, nombre: str, clave: str, ip: str) -> tuple[Usuario, str, str]:
    """Ingreso [API 3]: mismo 401 para usuario o contraseña; 403 si la cuenta no
    está vigente; ingreso fallido a la bitácora; rehash si cambiaron los parámetros.
    Devuelve (usuario, valor_sesion, valor_csrf)."""
    usuario = repositorio.obtener_usuario_por_nombre(db, nombre)
    if usuario is None:
        verificar(_HASH_FALSO, clave)  # iguala el tiempo
        # Sin usuario_id ni el texto escrito (podría ser una contraseña): solo IP.
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    if not verificar(usuario.contrasena_hash, clave):
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    dominio.exigir_vigencia(usuario, fecha_local(ahora_utc()))
    if necesita_rehash(usuario.contrasena_hash):
        usuario.contrasena_hash = hash_contrasena(clave)
    usuario.ultimo_ingreso = ahora_utc().replace(tzinfo=None)
    sesion_valor, csrf_valor = crear_sesion(db, usuario.id, ip)
    return usuario, sesion_valor, csrf_valor


def cerrar_sesion(db: Session, sesion_id: int) -> None:
    # `sesion` es tabla técnica: se puede borrar (salir la elimina de inmediato).
    repositorio.eliminar_sesion(db, sesion_id)


def solicitar_recuperacion(db: Session, correo_o_usuario: str) -> None:
    """Crea un enlace de recuperación de 30 min si la cuenta existe y está vigente [API 3].
    No revela si la cuenta existe (sin enumeración)."""
    identificador = correo_o_usuario.strip()
    usuario = repositorio.obtener_usuario_por_nombre_o_correo(db, identificador)
    ahora = ahora_utc()
    if usuario is None or not dominio.esta_en_vigencia(usuario, fecha_local(ahora)):
        return
    token_plano = secrets.token_urlsafe(32)
    momento = ahora.replace(tzinfo=None)
    enlace = repositorio.crear_enlace_recuperacion(
        db,
        usuario_id=usuario.id,
        token_hash=hash_token(token_plano),
        creado_en=momento,
        vence_en=momento + timedelta(minutes=MINUTOS_VIGENCIA_ENLACE),
    )
    _tokens_enlace_pendientes[enlace.id] = token_plano
    eventos.publicar(
        db,
        Evento.CONTRASENA_SOLICITADA,
        {"usuario_id": usuario.id, "enlace_id": enlace.id},
    )


def restablecer_contrasena(
    db: Session, token_plano: str, contrasena_nueva: str, ip: str = ""
) -> None:
    """Valida el enlace con bloqueo FOR UPDATE, actualiza la contraseña y cierra sesiones."""
    ahora = ahora_utc()
    momento = ahora.replace(tzinfo=None)
    enlace = repositorio.obtener_enlace_por_hash_bloqueado(db, hash_token(token_plano))
    if enlace is None or enlace.usado_en is not None or enlace.vence_en <= momento:
        raise EnlaceVencido()
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, enlace.usuario_id)
    if usuario is None:
        raise EnlaceVencido()
    dominio.exigir_vigencia(usuario, fecha_local(ahora))
    dominio.validar_politica_contrasena(contrasena_nueva, campo="contrasena_nueva")
    anteriores = repositorio.ultimas_contrasenas(db, usuario.id, MAX_CONTRASENAS_ANTERIORES)
    dominio.verificar_no_reutilizada(contrasena_nueva, [usuario.contrasena_hash, *anteriores])
    repositorio.registrar_contrasena_anterior(
        db,
        usuario.id,
        usuario.contrasena_hash,
        momento,
        mantener=MAX_CONTRASENAS_ANTERIORES,
    )
    estaba_forzado = usuario.debe_cambiar_contrasena
    usuario.contrasena_hash = hash_contrasena(contrasena_nueva)
    usuario.contrasena_cambiada_en = momento
    usuario.debe_cambiar_contrasena = False
    enlace.usado_en = momento
    repositorio.eliminar_sesiones_usuario(db, usuario.id)
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    actor = SimpleNamespace(id=usuario.id, rol=rol.codigo if rol else None, ip=ip)
    bitacora.registrar(
        db,
        actor,
        "modificar",
        tabla="usuario",
        registro_id=usuario.id,
        antes={"debe_cambiar_contrasena": estaba_forzado},
        despues={"debe_cambiar_contrasena": False, "restablecimiento": True},
    )


def _serializar_cuenta(db: Session, usuario: Usuario, permisos: set[str]) -> dict:
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre_completo": usuario.nombre_completo,
        "documento": usuario.documento,
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
        "dependencia": usuario.dependencia,
        "rol": {"codigo": rol.codigo, "nombre": rol.nombre} if rol else None,
        "permisos": sorted(permisos),
        "ultimo_ingreso": (usuario.ultimo_ingreso.isoformat() if usuario.ultimo_ingreso else None),
        "contrasena_cambiada_en": usuario.contrasena_cambiada_en.isoformat(),
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
        "version": usuario.version,
    }


def obtener_cuenta(db: Session, actor: UsuarioActual) -> dict:
    """Datos de Mi cuenta del usuario conectado [API 3]."""
    usuario = repositorio.obtener_usuario_por_id(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    return _serializar_cuenta(db, usuario, set(actor.permisos))


def actualizar_cuenta(
    db: Session,
    actor: UsuarioActual,
    *,
    correo: str,
    telefono: str | None,
    cargo: str | None,
    version: int,
) -> dict:
    """Edita correo, teléfono y cargo del usuario conectado con control de versión."""
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    if usuario.version != version:
        raise Conflicto(
            "Otra persona cambió este registro; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    correo_limpio = correo.strip()
    telefono_limpio = telefono.strip() if telefono else None
    cargo_limpio = cargo.strip() if cargo else None

    antes = {
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
    }
    despues = {
        "correo": correo_limpio,
        "telefono": telefono_limpio,
        "cargo": cargo_limpio,
    }
    cambios_antes = {k: v for k, v in antes.items() if despues[k] != v}
    cambios_despues = {k: despues[k] for k in cambios_antes}
    if cambios_despues:
        usuario.correo = correo_limpio
        usuario.telefono = telefono_limpio
        usuario.cargo = cargo_limpio
        db.flush()
        bitacora.registrar(
            db,
            actor,
            "modificar",
            tabla="usuario",
            registro_id=usuario.id,
            antes=cambios_antes,
            despues=cambios_despues,
        )
    return _serializar_cuenta(db, usuario, set(actor.permisos))


def cambiar_contrasena_propia(
    db: Session,
    actor: UsuarioActual,
    *,
    contrasena_actual: str,
    contrasena_nueva: str,
) -> None:
    """Cambia la contraseña del usuario conectado y cierra las demás sesiones [API 3], [S-39]."""
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    if not verificar(usuario.contrasena_hash, contrasena_actual):
        raise DatosInvalidos(
            {"contrasena_actual": "La contraseña actual no es correcta."},
            mensaje="La contraseña actual no es correcta.",
        )
    dominio.validar_politica_contrasena(contrasena_nueva, campo="contrasena_nueva")
    anteriores = repositorio.ultimas_contrasenas(db, usuario.id, MAX_CONTRASENAS_ANTERIORES)
    dominio.verificar_no_reutilizada(contrasena_nueva, [usuario.contrasena_hash, *anteriores])
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.registrar_contrasena_anterior(
        db,
        usuario.id,
        usuario.contrasena_hash,
        momento,
        mantener=MAX_CONTRASENAS_ANTERIORES,
    )
    estaba_forzado = usuario.debe_cambiar_contrasena
    usuario.contrasena_hash = hash_contrasena(contrasena_nueva)
    usuario.contrasena_cambiada_en = momento
    usuario.debe_cambiar_contrasena = False
    repositorio.eliminar_sesiones_usuario(db, usuario.id, excepto_sesion_id=actor.sesion_id)
    bitacora.registrar(
        db,
        actor,
        "modificar",
        tabla="usuario",
        registro_id=usuario.id,
        antes={"debe_cambiar_contrasena": estaba_forzado},
        despues={"debe_cambiar_contrasena": False, "cambio_propio": True},
    )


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
