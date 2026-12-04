"""Registros (logs) en JSON [LT 11.6].

- Un identificador por petición (de `X-Request-ID` que pone Nginx, o generado).
- Nivel y módulo.
- Sin datos personales ni de salud, sin cuerpos de petición, cookies ni
  encabezados `Authorization`, `Cookie`, `X-CSRF-Token`.

La bitácora legal es otra cosa y vive en `auditoria` (T8).
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

# Identificador de la petición en curso (lo lee el formateador).
id_peticion_var: ContextVar[str] = ContextVar("id_peticion", default="-")

# Claves que nunca deben quedar en un registro: credenciales y datos personales
# (nombre, documento y demás identificadores del paciente) [LT 11.6], [LT 11.5].
_SENSIBLES = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-csrf-token",
    "sgda_sesion",
    "sgda_csrf",
    "password",
    "contrasena",
    "clave",
    "token",
    "documento",
    "cedula",
    "historia_clinica",
}

# Formato aceptable para un X-Request-ID que viene de afuera: Nginx genera un
# `$request_id` (32 hex). No se confía a ciegas en el encabezado (uno muy largo o
# con caracteres raros); si no cumple, se genera uno nuevo.
_PATRON_ID_PETICION = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _id_peticion_valido(bruto: bytes | None) -> str:
    if bruto is not None:
        texto = bruto.decode("ascii", "ignore")
        if _PATRON_ID_PETICION.fullmatch(texto):
            return texto
    return uuid.uuid4().hex


# Atributos estándar de LogRecord (para no repetirlos como "extra").
_ESTANDAR = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class FiltroSensibles(logging.Filter):
    """Oculta valores sensibles que se hayan pasado por error como `extra`."""

    def filter(self, record: logging.LogRecord) -> bool:
        for clave in list(record.__dict__):
            if clave.lower() in _SENSIBLES:
                record.__dict__[clave] = "***"
        return True


class FormateadorJson(logging.Formatter):
    """Formatea cada registro como una línea JSON."""

    def format(self, record: logging.LogRecord) -> str:
        datos: dict[str, Any] = {
            "momento": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "nivel": record.levelname,
            "modulo": record.name,
            "mensaje": record.getMessage(),
            "id_peticion": id_peticion_var.get(),
        }
        for clave, valor in record.__dict__.items():
            if clave in _ESTANDAR or clave in datos or clave.startswith("_"):
                continue
            datos[clave] = "***" if clave.lower() in _SENSIBLES else valor
        if record.exc_info:
            datos["error"] = self.formatException(record.exc_info)
        return json.dumps(datos, ensure_ascii=False, default=str)


def configurar_registro(nivel: str | int = "INFO") -> None:
    """Deja un único manejador con formato JSON en el registro raíz."""
    raiz = logging.getLogger()
    raiz.setLevel(nivel)
    for manejador in list(raiz.handlers):
        raiz.removeHandler(manejador)
    manejador = logging.StreamHandler()
    manejador.setFormatter(FormateadorJson())
    manejador.addFilter(FiltroSensibles())
    raiz.addHandler(manejador)


_log_acceso = logging.getLogger("sgda.acceso")


class MiddlewareRegistro:
    """ASGI: fija el id de la petición, lo devuelve en `X-Request-ID` y registra
    el acceso (método, ruta sin parámetros, estado y duración). Nunca registra
    cuerpos, cookies ni encabezados sensibles [LT 11.6]."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        cabeceras = dict(scope.get("headers") or [])
        rid = _id_peticion_valido(cabeceras.get(b"x-request-id"))
        scope.setdefault("state", {})["id_peticion"] = rid
        token = id_peticion_var.set(rid)
        inicio = time.perf_counter()
        estado = {"codigo": 0}

        async def enviar(mensaje: dict) -> None:
            if mensaje["type"] == "http.response.start":
                estado["codigo"] = mensaje["status"]
                cabs = list(mensaje.get("headers") or [])
                cabs.append((b"x-request-id", rid.encode("ascii")))
                mensaje = {**mensaje, "headers": cabs}
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        finally:
            ms = round((time.perf_counter() - inicio) * 1000, 1)
            ruta = scope.get("path") or ""
            # /salud es un sondeo cada pocos segundos: a DEBUG para no inundar el log
            # (ni la bitácora: esto es registro técnico, no auditoría).
            nivel = logging.DEBUG if ruta.endswith(("/salud", "/salud/vivo")) else logging.INFO
            _log_acceso.log(
                nivel,
                "acceso",
                extra={
                    "metodo": scope.get("method"),
                    "ruta": ruta,
                    "estado": estado["codigo"],
                    "ms": ms,
                },
            )
            id_peticion_var.reset(token)
