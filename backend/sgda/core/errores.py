"""Errores de dominio y formato único de respuesta [LT 12], [API 1.9].

Un solo juego de manejadores traduce las excepciones al formato:

    {"error": {"codigo": "...", "mensaje": "...", "campos": {...}}}

Los mensajes son del glosario, sin códigos internos ni trazas.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm.exc import StaleDataError

from sgda.core.config import ajustes
from sgda.core.registro import id_peticion_var

_log = logging.getLogger("sgda.error")


class Codigos:
    """Códigos de error en un solo lugar: nadie escribe la cadena suelta [API 1.9]."""

    # 400
    DATOS_INVALIDOS = "datos_invalidos"
    FILTRO_NO_PERMITIDO = "filtro_no_permitido"
    RANGO_INVALIDO = "rango_invalido"
    # 401 / 403 / 404
    SIN_SESION = "sin_sesion"
    CREDENCIALES_INVALIDAS = "credenciales_invalidas"
    SIN_PERMISO = "sin_permiso"
    CSRF_INVALIDO = "csrf_invalido"
    CUENTA_DESACTIVADA = "cuenta_desactivada"
    NO_ENCONTRADO = "no_encontrado"
    # 409
    CAMBIO_CONCURRENTE = "cambio_concurrente"
    TAREA_EN_CURSO = "tarea_en_curso"
    PERIODO_APROBADO = "periodo_aprobado"
    PERIODO_EN_REVISION = "periodo_en_revision"
    CORTE_PASADO = "corte_pasado"
    ANTES_DEL_CORTE = "antes_del_corte"
    ENVIO_VENCIDO = "envio_vencido"
    FUERA_DE_VENTANA = "fuera_de_ventana"
    VERSION_NO_VIGENTE = "version_no_vigente"
    EDICION_VENCIDA = "edicion_vencida"
    YA_ENVIADO = "ya_enviado"
    YA_EXISTE = "ya_existe"
    CAMBIO_DIETA_REPETIDO = "cambio_dieta_repetido"
    REQUIERE_CONFIRMACION = "requiere_confirmacion"
    OBSERVACIONES_ABIERTAS = "observaciones_abiertas"
    NOVEDADES_ABIERTAS = "novedades_abiertas"
    CONTRASENA_REUTILIZADA = "contrasena_reutilizada"
    ENLACE_VENCIDO = "enlace_vencido"
    # 5xx
    ERROR_INTERNO = "error_interno"


def cuerpo_error(codigo: str, mensaje: str, campos: dict[str, str] | None = None) -> dict:
    """Arma el cuerpo único de error [API 1.9]."""
    return {"error": {"codigo": codigo, "mensaje": mensaje, "campos": campos or {}}}


# --- Excepciones de dominio [LT 12] ---------------------------------------------


class ErrorDominio(Exception):
    """Base de los errores de dominio. `core` la traduce al formato de la API."""

    http: int = 400
    codigo: str = Codigos.DATOS_INVALIDOS

    def __init__(self, mensaje: str, campos: dict[str, str] | None = None) -> None:
        self.mensaje = mensaje
        self.campos = campos or {}
        super().__init__(mensaje)


class DatosInvalidos(ErrorDominio):
    http = 400
    codigo = Codigos.DATOS_INVALIDOS

    def __init__(self, campos: dict[str, str], mensaje: str | None = None) -> None:
        super().__init__(mensaje or "Hay datos que no pasan la validación.", campos)


class RangoInvalido(ErrorDominio):
    http = 400
    codigo = Codigos.RANGO_INVALIDO

    def __init__(self, mensaje: str | None = None, campos: dict[str, str] | None = None) -> None:
        super().__init__(mensaje or "El rango de fechas no es válido o supera el máximo.", campos)


class SinSesion(ErrorDominio):
    http = 401
    codigo = Codigos.SIN_SESION

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(mensaje or "Inicie sesión para continuar.")


class SinPermiso(ErrorDominio):
    http = 403
    codigo = Codigos.SIN_PERMISO

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(mensaje or "No tiene permiso para esta operación.")


class NoEncontrado(ErrorDominio):
    http = 404
    codigo = Codigos.NO_ENCONTRADO

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(mensaje or "No existe o está fuera de su alcance.")


class Conflicto(ErrorDominio):
    http = 409

    def __init__(self, mensaje: str, codigo: str) -> None:
        self.codigo = codigo
        super().__init__(mensaje)


# --- Manejadores ----------------------------------------------------------------


def _respuesta(status: int, codigo: str, mensaje: str, campos: dict[str, str] | None = None):
    return JSONResponse(status_code=status, content=cuerpo_error(codigo, mensaje, campos))


async def _manejar_dominio(_: Request, exc: ErrorDominio) -> JSONResponse:
    return _respuesta(exc.http, exc.codigo, exc.mensaje, exc.campos)


async def _manejar_validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
    errores = exc.errors()
    # Un parámetro no declarado en un esquema de consulta extra="forbid".
    for e in errores:
        loc = e.get("loc") or ()
        if e.get("type") == "extra_forbidden" and loc and loc[0] == "query":
            campo = str(loc[-1])
            return _respuesta(
                400,
                Codigos.FILTRO_NO_PERMITIDO,
                "Ese filtro no está permitido en esta lista.",
                {campo: "Filtro no permitido"},
            )
    campos: dict[str, str] = {}
    for e in errores:
        loc = e.get("loc") or ()
        campo = str(loc[-1]) if loc else "_"
        campos[campo] = e.get("msg", "Dato inválido")
    return _respuesta(400, Codigos.DATOS_INVALIDOS, "Hay datos que no pasan la validación.", campos)


async def _manejar_cambio_concurrente(_: Request, __: StaleDataError) -> JSONResponse:
    return _respuesta(
        409,
        Codigos.CAMBIO_CONCURRENTE,
        "Otra persona cambió este registro; recarga para ver sus cambios.",
    )


async def _manejar_inesperado(_: Request, exc: Exception) -> JSONResponse:
    # La traza va al registro del servidor, nunca al cliente ni a la bitácora.
    _log.exception("error no controlado")
    rid = id_peticion_var.get()
    return _respuesta(
        500,
        Codigos.ERROR_INTERNO,
        f"Ocurrió un error inesperado. Código para soporte: {rid}.",
    )


def registrar_manejadores_error(app: FastAPI) -> None:
    """Registra el único juego de manejadores de error en la aplicación."""
    app.add_exception_handler(ErrorDominio, _manejar_dominio)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _manejar_validacion)  # type: ignore[arg-type]
    app.add_exception_handler(StaleDataError, _manejar_cambio_concurrente)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _manejar_inesperado)


def url_openapi_docs() -> str | None:
    """OpenAPI en /api/v1/docs solo en desarrollo [API, encabezado]. Lo usa main.py (T18)."""
    return "/api/v1/docs" if ajustes.es_desarrollo else None


def url_openapi_esquema() -> str | None:
    return "/api/v1/openapi.json" if ajustes.es_desarrollo else None


__all__ = [
    "Codigos",
    "Conflicto",
    "DatosInvalidos",
    "ErrorDominio",
    "NoEncontrado",
    "RangoInvalido",
    "SinPermiso",
    "SinSesion",
    "cuerpo_error",
    "registrar_manejadores_error",
    "url_openapi_docs",
    "url_openapi_esquema",
]
