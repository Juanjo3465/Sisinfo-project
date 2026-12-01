"""Sesión, CSRF, permisos y contraseñas [LT 11.1], [LT 11.2], [LT 11.3], [API 1.3].

`core.seguridad` NO importa `acceso`: `acceso` registra aquí su resolutor de sesión
(regla 4). El manejo de la sesión usa su propia sesión de BD corta [LT 7.2 regla 5].
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Request, Response

from sgda.core.db import FabricaSesion
from sgda.core.errores import CsrfInvalido, SinPermiso, SinSesion
from sgda.core.registro import id_peticion_var
from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.seguridad")

COOKIE_SESION = "sgda_sesion"
COOKIE_CSRF = "sgda_csrf"
_METODOS_SEGUROS = frozenset({"GET", "HEAD", "OPTIONS"})

# Argon2id, 19 MiB (mínimo OWASP) [LT 11.2].
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)


@dataclass(frozen=True)
class UsuarioActual:
    id: int
    usuario: str
    nombre: str
    rol: str
    rol_base: str | None
    es_lider: bool
    permisos: frozenset[str]
    sesion_id: int
    ip: str = ""
    pantalla_inicio: str = "/"
    debe_cambiar_contrasena: bool = False
    # Hash del CSRF de la sesión (para comparar X-CSRF-Token); no es dato sensible.
    csrf_hash: bytes = b""


# --- Contraseñas [LT 11.2] ------------------------------------------------------


def hash_contrasena(clave: str) -> str:
    return _hasher.hash(clave)


def verificar(hash_guardado: str, clave: str) -> bool:
    try:
        return _hasher.verify(hash_guardado, clave)
    except (VerifyMismatchError, InvalidHashError):
        return False


def necesita_rehash(hash_guardado: str) -> bool:
    try:
        return _hasher.check_needs_rehash(hash_guardado)
    except InvalidHashError:
        return True


def hash_token(valor: str) -> bytes:
    """SHA-256 de un token (sesión, CSRF, recuperación) -> BINARY(32)."""
    return hashlib.sha256(valor.encode("utf-8")).digest()


# --- Resolutor de sesión (lo registra `acceso`) [LT 11.1] -----------------------

Resolutor = Callable[..., "UsuarioActual | None"]
_resolutor: Resolutor | None = None


def registrar_resolutor_sesion(funcion: Resolutor) -> None:
    global _resolutor
    _resolutor = funcion


def usuario_actual(request: Request) -> UsuarioActual:
    """Dependencia de FastAPI: resuelve la sesión en su propia sesión de BD corta,
    valida CSRF en métodos que no son GET/HEAD/OPTIONS [API 1.3]."""
    if _resolutor is None:  # pragma: no cover - lo registra acceso al arrancar
        raise RuntimeError("No hay resolutor de sesión registrado.")
    valor = request.cookies.get(COOKIE_SESION)
    if not valor:
        raise SinSesion()
    ip = request.client.host if request.client else ""
    with FabricaSesion() as db:
        usuario = _resolutor(db, hash_token(valor), ahora_utc())
        db.commit()
    if usuario is None:
        raise SinSesion()
    if request.method not in _METODOS_SEGUROS:
        enviado = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(hash_token(enviado), usuario.csrf_hash):
            raise CsrfInvalido()
    return replace(usuario, ip=ip)


# --- Eventos de seguridad y permisos [LT 11.3] ----------------------------------
# `acceso` y `auditoria` son del mismo nivel (no se importan entre sí). Por eso los
# eventos de seguridad (permiso_negado, ingreso_fallido) pasan por este hook de
# core: `auditoria` registra el logger al arrancar (regla 4) y `acceso`/`exigir_
# permiso` solo notifican, sin importar `auditoria`.

PERMISO_NEGADO = "permiso_negado"
INGRESO_FALLIDO = "ingreso_fallido"
CIERRE_SESION = "cierre_sesion"

_Registrador = Callable[["UsuarioActual | None", str, str], None]
_registradores: list[_Registrador] = []


def registrar_al_evento_seguridad(funcion: _Registrador) -> None:
    """`auditoria` registra aquí el log de eventos de seguridad (regla 4)."""
    _registradores.append(funcion)


def notificar_evento_seguridad(usuario: UsuarioActual | None, accion: str, ip: str = "") -> None:
    """Notifica un evento de seguridad (permiso_negado, ingreso_fallido). `ip` es
    para los casos sin usuario (ingreso fallido), donde no hay de dónde sacarla.

    Un fallo al registrar (base caída, timeout) NO debe tumbar la respuesta: el
    usuario tiene que recibir su 403/401, no un 500 por un problema de auditoría.
    Se deja en el log técnico con el id de la petición y se sigue [LT 11.6]."""
    for registrar in _registradores:
        try:
            registrar(usuario, accion, ip)
        except Exception:  # noqa: BLE001 - un fallo de auditoría no puede tumbar la respuesta
            _log.exception(
                "no se pudo registrar el evento de seguridad %s (peticion=%s)",
                accion,
                id_peticion_var.get(),
            )


def exigir_permiso(usuario: UsuarioActual, codigo: str) -> None:
    """Lanza SinPermiso (403) si el código no está en los permisos del usuario.
    Nunca pregunta por el nombre del rol [LT 11.3]."""
    if codigo not in usuario.permisos:
        notificar_evento_seguridad(usuario, PERMISO_NEGADO)
        raise SinPermiso()


# --- Cookies [LT 11.1], [API 1.3] -----------------------------------------------


def poner_cookies_sesion(respuesta: Response, sesion: str, csrf: str) -> None:
    seguro = not ajustes_es_desarrollo()
    respuesta.set_cookie(
        COOKIE_SESION, sesion, httponly=True, secure=seguro, samesite="strict", path="/"
    )
    respuesta.set_cookie(
        COOKIE_CSRF, csrf, httponly=False, secure=seguro, samesite="strict", path="/"
    )


def borrar_cookies_sesion(respuesta: Response) -> None:
    respuesta.delete_cookie(COOKIE_SESION, path="/")
    respuesta.delete_cookie(COOKIE_CSRF, path="/")


def ajustes_es_desarrollo() -> bool:
    # Import diferido para no acoplar el módulo a la configuración en import time.
    from sgda.core.config import ajustes

    return ajustes.es_desarrollo
