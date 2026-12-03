"""Reglas de dominio puras de `acceso` [MD 4], [API 3], [LT 11.2], [SUP S-38/S-39].

No accede a base de datos ni a FastAPI; concentra validaciones de contraseñas,
vigencia de acceso, permisos extra otorgables y parámetros de supuestos.
"""

from __future__ import annotations

import secrets
import string
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import Protocol

from sgda.core.errores import Codigos, DatosInvalidos, ErrorDominio
from sgda.core.seguridad import verificar

# Parámetros de reglas y supuestos (fáciles de ajustar si cambian) [CLAUDE.md], [SUP].
LONGITUD_MIN_CONTRASENA = 12
LONGITUD_MAX_CONTRASENA = 128
MAX_CONTRASENAS_ANTERIORES = 5
MINUTOS_VIGENCIA_ENLACE = 30
VENCIMIENTO_MAX_SESION = timedelta(hours=12)
BLOQUEO_POR_CUENTA = False  # [SUP S-38] límite por IP en Nginx (10/min), sin bloqueo por cuenta
SESIONES_CONCURRENTES = True  # [SUP S-39] se permiten sesiones concurrentes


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


class ContrasenaReutilizada(ErrorDominio):
    http = 409
    codigo = Codigos.CONTRASENA_REUTILIZADA

    def __init__(self) -> None:
        super().__init__(
            f"La contraseña nueva no puede ser igual a ninguna de las últimas "
            f"{MAX_CONTRASENAS_ANTERIORES} contraseñas."
        )


class EnlaceVencido(ErrorDominio):
    http = 409
    codigo = Codigos.ENLACE_VENCIDO

    def __init__(self) -> None:
        super().__init__("El enlace de recuperación es inválido, ya fue usado o está vencido.")


class _UsuarioVigencia(Protocol):
    estado: str
    acceso_desde: date
    acceso_hasta: date | None


class _RolBasico(Protocol):
    codigo: str


class _PermisoBasico(Protocol):
    codigo: str
    otorgable: bool
    rol_base_permitido: str | None


def errores_politica_contrasena(clave: str) -> list[str]:
    """Evalúa la política de contraseñas [API 3], [CF «Mi cuenta»] y lista requisitos faltantes."""
    errores: list[str] = []
    if len(clave) < LONGITUD_MIN_CONTRASENA:
        errores.append(f"al menos {LONGITUD_MIN_CONTRASENA} caracteres")
    if len(clave) > LONGITUD_MAX_CONTRASENA:
        errores.append(f"como máximo {LONGITUD_MAX_CONTRASENA} caracteres")
    if not any(c.isupper() for c in clave):
        errores.append("al menos una letra mayúscula")
    if not any(c.islower() for c in clave):
        errores.append("al menos una letra minúscula")
    if not any(c.isascii() and c.isdigit() for c in clave):
        errores.append("al menos un número")
    return errores


def validar_politica_contrasena(clave: str, campo: str = "contrasena_nueva") -> None:
    """Exige la política de contraseñas; lanza 400 `datos_invalidos` con detalle por requisito."""
    faltantes = errores_politica_contrasena(clave)
    if faltantes:
        detalle = "La contraseña debe tener " + ", ".join(faltantes) + "."
        raise DatosInvalidos({campo: detalle}, mensaje=detalle)


def verificar_no_reutilizada(
    clave: str,
    hashes_anteriores: Sequence[str],
    *,
    hash_actual: str | None = None,
) -> None:
    """Rechaza con 409 `contrasena_reutilizada` si coincide con las últimas 5 [MD 4], [LT 11.2]."""
    candidatos = ([hash_actual] if hash_actual else []) + list(hashes_anteriores)
    for hash_guardado in candidatos[:MAX_CONTRASENAS_ANTERIORES]:
        if verificar(hash_guardado, clave):
            raise ContrasenaReutilizada()


def validar_rango_vigencia(acceso_desde: date, acceso_hasta: date | None) -> None:
    """Valida que `acceso_hasta` no sea anterior a `acceso_desde`."""
    if acceso_hasta is not None and acceso_hasta < acceso_desde:
        raise DatosInvalidos(
            {
                "acceso_hasta": (
                    "La fecha 'acceso_hasta' debe ser posterior o igual a 'acceso_desde'."
                )
            },
            mensaje="La vigencia de acceso no es válida.",
        )


def esta_en_vigencia(usuario: _UsuarioVigencia, hoy_local: date) -> bool:
    """Verdadero si la cuenta está activa y `hoy_local` cae en [acceso_desde, acceso_hasta]."""
    if usuario.estado != "activo" or usuario.acceso_desde > hoy_local:
        return False
    return usuario.acceso_hasta is None or usuario.acceso_hasta >= hoy_local


def exigir_vigencia(usuario: _UsuarioVigencia, hoy_local: date) -> None:
    """Lanza 403 `cuenta_desactivada` si la cuenta no está vigente [API 3]."""
    if not esta_en_vigencia(usuario, hoy_local):
        raise CuentaDesactivada()


def validar_permisos_extra(
    rol_objetivo: _RolBasico,
    permisos_solicitados: Iterable[str],
    catalogo: Mapping[str, _PermisoBasico] | Iterable[_PermisoBasico],
    *,
    codigo_base: str | None = None,
) -> list[_PermisoBasico]:
    """Valida que `permisos_solicitados` sean otorgables y permitidos para el rol base [MD 4].

    Si `rol_objetivo` es un rol líder (`es_lider=True`), exige `codigo_base` explícito
    para evitar respaldos silenciosos.
    """
    if getattr(rol_objetivo, "es_lider", False) and not codigo_base:
        raise ValueError("Un rol líder requiere `codigo_base` explícito.")
    por_codigo = catalogo if isinstance(catalogo, Mapping) else {p.codigo: p for p in catalogo}
    base = codigo_base or rol_objetivo.codigo
    resultado: list[_PermisoBasico] = []
    vistos: set[str] = set()
    for codigo in permisos_solicitados:
        if codigo in vistos:
            continue
        vistos.add(codigo)
        permiso = por_codigo.get(codigo)
        if permiso is None or not permiso.otorgable or permiso.rol_base_permitido != base:
            raise DatosInvalidos(
                {"permisos_extra": "Contiene permisos no otorgables para el rol indicado."},
                mensaje=(
                    "Alguno de los permisos adicionales seleccionados no está disponible "
                    "para este rol."
                ),
            )
        resultado.append(permiso)
    return resultado


def generar_contrasena_temporal(longitud: int = 16) -> str:
    """Genera una contraseña temporal aleatoria que cumple la política [D2]."""
    tam = max(longitud, LONGITUD_MIN_CONTRASENA)
    mayus = string.ascii_uppercase
    minus = string.ascii_lowercase
    digs = string.digits
    todos = mayus + minus + digs
    chars = [
        secrets.choice(mayus),
        secrets.choice(minus),
        secrets.choice(digs),
        *[secrets.choice(todos) for _ in range(tam - 3)],
    ]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)
