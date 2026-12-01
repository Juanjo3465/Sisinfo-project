"""Servicio de la bitácora [MD 14], [API 1.11], [LT 6].

- `registrar(...)`: escribe en la bitácora DENTRO de la transacción del caso de uso
  (si la operación se revierte, la fila tampoco queda).
- `registrar_evento_seguridad(...)`: eventos que ocurren cuando el caso de uso se
  revierte (403, ingreso fallido). Se escriben en una sesión APARTE y corta, para
  que sobrevivan al rollback.
- `diferencias(...)`: deja en `antes`/`despues` solo los campos que cambiaron.

No hay endpoint de consulta en el MVP [API 1.11].
"""

from __future__ import annotations

from datetime import date, time
from decimal import Decimal
from enum import Enum
from typing import Any

from sgda.core.db import FabricaSesion
from sgda.core.registro import id_peticion_var
from sgda.core.tiempo import ahora_utc
from sgda.modulos.auditoria.modelos import Bitacora

# La bitácora NO se borra: hay que cuidar qué entra. Nunca secretos (contraseñas,
# hashes, tokens, CSRF): esas claves se enmascaran [LT 11.6]. Por ahora se guardan
# solo los valores de los campos que cambiaron; si más adelante se decide excluir
# también datos del paciente, se amplía esta lista.
_SUBCADENAS_SENSIBLES = ("contrasena", "contraseña", "password", "token", "csrf", "secret")
_ENMASCARADO = "***"


class Acciones:
    """Acciones de la bitácora [MD 14]. Cada paquete agrega las suyas."""

    CREAR = "crear"
    MODIFICAR = "modificar"
    ANULAR = "anular"
    PUBLICAR = "publicar"
    APROBAR = "aprobar"
    EXPORTAR = "exportar"
    DESCARGAR = "descargar"
    INGRESO_FALLIDO = "ingreso_fallido"
    PERMISO_NEGADO = "permiso_negado"
    CIERRE_SESION = "cierre_sesion"


def diferencias(antes: dict, despues: dict) -> tuple[dict, dict]:
    """Devuelve (antes, despues) solo con los campos que cambiaron [API 1.11]."""
    claves = [k for k in despues if antes.get(k) != despues.get(k)]
    return ({k: antes.get(k) for k in claves}, {k: despues.get(k) for k in claves})


def _es_sensible(clave: str) -> bool:
    baja = clave.lower()
    return baja.endswith("_hash") or any(s in baja for s in _SUBCADENAS_SENSIBLES)


def _sanear(valor: Any, clave: str | None = None) -> Any:
    """Deja el valor listo para el JSON de la bitácora, de forma estable y segura.

    - Campos sensibles (contraseñas, hashes, tokens, CSRF) -> `***`.
    - Tipos no serializables de JSON: Decimal -> texto (sin perder precisión),
      fechas/horas -> ISO 8601, Enum -> su valor, bytes -> `***`. Si no, `registrar`
      fallaría en pleno caso de uso y revertiría la operación del usuario por un
      problema de auditoría.
    """
    if clave is not None and _es_sensible(clave):
        return _ENMASCARADO
    if isinstance(valor, dict):
        return {k: _sanear(v, k) for k, v in valor.items()}
    if isinstance(valor, list | tuple | set):
        return [_sanear(v) for v in valor]
    if isinstance(valor, bool):  # antes que int (bool es subclase de int): es JSON válido
        return valor
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, date | time):  # date cubre datetime (subclase)
        return valor.isoformat()
    if isinstance(valor, Enum):
        return _sanear(valor.value)
    if isinstance(valor, bytes | bytearray):
        return _ENMASCARADO
    return valor


def _sanear_dict(datos: dict | None) -> dict | None:
    return None if datos is None else _sanear(datos)


def _fila(
    usuario: Any,
    accion: str,
    tabla: str | None,
    registro_id: int | None,
    antes: dict | None,
    despues: dict | None,
    ip: str | None = None,
) -> Bitacora:
    return Bitacora(
        en=ahora_utc().replace(tzinfo=None),  # UTC, sin zona (DATETIME de MySQL)
        usuario_id=getattr(usuario, "id", None),
        rol=getattr(usuario, "rol", None),
        ip=ip if ip is not None else getattr(usuario, "ip", None),
        accion=accion,
        tabla=tabla,
        registro_id=registro_id,
        antes=_sanear_dict(antes),
        despues=_sanear_dict(despues),
        id_peticion=id_peticion_var.get(),
    )


def registrar(
    db,
    usuario: Any,
    accion: str,
    tabla: str | None = None,
    registro_id: int | None = None,
    antes: dict | None = None,
    despues: dict | None = None,
) -> None:
    """Escribe en la bitácora en la MISMA transacción del caso de uso."""
    db.add(_fila(usuario, accion, tabla, registro_id, antes, despues))


def registrar_evento_seguridad(
    usuario: Any,
    accion: str,
    tabla: str | None = None,
    registro_id: int | None = None,
    ip: str | None = None,
) -> None:
    """Escribe un evento de seguridad en una sesión APARTE (sobrevive al rollback
    del caso de uso que lo originó: 403, ingreso fallido).

    Llamar SOLO desde manejadores de error/seguridad, nunca desde la lógica de un
    caso de uso: como confirma en su propia sesión, un reintento por deadlock de
    `@caso_de_uso` la duplicaría. En el ingreso fallido no hay usuario; se guarda la
    `ip` y la acción como indicador, nunca el texto escrito en el usuario (podría
    ser una contraseña)."""
    with FabricaSesion() as db, db.begin():
        db.add(_fila(usuario, accion, tabla, registro_id, None, None, ip))
