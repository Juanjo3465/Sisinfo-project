"""Errores de dominio y formato único de respuesta [LT 12], [API 1.9].

Un solo juego de manejadores traduce las excepciones al formato:

    {"error": {"codigo": "...", "mensaje": "...", "campos": {...}}}

Los mensajes son del glosario, sin códigos internos ni trazas.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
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
    OPERACION_NO_PERMITIDA = "operacion_no_permitida"
    # 500 (configuración incompleta del sistema: no la arregla el usuario)
    CONFIGURACION_INCOMPLETA = "configuracion_incompleta"
    # 503 (infraestructura: no es un bug, el usuario reintenta)
    SISTEMA_OCUPADO = "sistema_ocupado"
    SERVICIO_NO_DISPONIBLE = "servicio_no_disponible"
    # 5xx (bug)
    ERROR_INTERNO = "error_interno"


# Códigos de MySQL que se traducen de forma específica.
_MYSQL_DUPLICADO = 1062  # Duplicate entry (restricción única)
_MYSQL_OCUPADO = frozenset({1205, 1213})  # lock wait timeout; deadlock (tras reintento)
_MYSQL_CONEXION = frozenset({2002, 2003, 2006, 2013, 2055})  # la base no responde


def cuerpo_error(
    codigo: str,
    mensaje: str,
    campos: dict[str, str] | None = None,
    efectos: Any = None,
) -> dict:
    """Arma el cuerpo único de error [API 1.9]."""
    error: dict[str, Any] = {"codigo": codigo, "mensaje": mensaje, "campos": campos or {}}
    if efectos is not None:
        error["efectos"] = efectos
    return {"error": error}


def mensaje_seguro(exc: Exception) -> str:
    """Mensaje de un fallo apto para guardar (`trabajo.ultimo_error`) o mostrar, sin
    datos personales ni detalles internos [LT 11.5], [LT 11.6].

    Un error de dominio ya trae un mensaje del glosario (sin datos sensibles). Para
    cualquier otro se devuelve algo genérico: la traza completa va al log técnico,
    no a la base ni al cliente. Nunca `str(exc)` directo (puede traer valores de una
    consulta con nombres o documentos)."""
    if isinstance(exc, ErrorDominio):
        return exc.mensaje
    return "Error interno al procesar; el equipo fue notificado."


# --- Excepciones de dominio [LT 12] ---------------------------------------------


class ErrorDominio(Exception):
    """Base de los errores de dominio. `core` la traduce al formato de la API."""

    http: int = 400
    codigo: str = Codigos.DATOS_INVALIDOS

    def __init__(
        self, mensaje: str, campos: dict[str, str] | None = None, efectos: Any = None
    ) -> None:
        self.mensaje = mensaje
        self.campos = campos or {}
        self.efectos = efectos
        super().__init__(mensaje)


class ConfiguracionIncompleta(ErrorDominio):
    """Falta un dato de configuración (p. ej. una franja del día siguiente): es un problema
    del sistema, no del usuario [API 1.9]. Responde 500 con su código."""

    http = 500
    codigo = Codigos.CONFIGURACION_INCOMPLETA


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


class CsrfInvalido(ErrorDominio):
    http = 403
    codigo = Codigos.CSRF_INVALIDO

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(mensaje or "La petición no trae un token CSRF válido.")


class NoEncontrado(ErrorDominio):
    """404. Se usa tanto cuando el registro no existe como cuando existe pero es de
    otro usuario o está fuera de su alcance (p. ej. `GET /trabajos/{id}` de otro
    usuario): mismo 404, para no revelar que existe [API 1.4 «alcance»]."""

    http = 404
    codigo = Codigos.NO_ENCONTRADO

    def __init__(self, mensaje: str | None = None) -> None:
        super().__init__(mensaje or "No existe o está fuera de su alcance.")


class Conflicto(ErrorDominio):
    http = 409

    def __init__(
        self,
        mensaje: str,
        codigo: str,
        campos: dict[str, str] | None = None,
        efectos: Any = None,
    ) -> None:
        self.codigo = codigo
        super().__init__(mensaje, campos=campos, efectos=efectos)


# --- Manejadores ----------------------------------------------------------------


def _respuesta(
    status: int,
    codigo: str,
    mensaje: str,
    campos: dict[str, str] | None = None,
    efectos: Any = None,
):
    return JSONResponse(status_code=status, content=cuerpo_error(codigo, mensaje, campos, efectos))


async def _manejar_dominio(_: Request, exc: ErrorDominio) -> JSONResponse:
    return _respuesta(exc.http, exc.codigo, exc.mensaje, exc.campos, exc.efectos)


_MENSAJES_VALIDACION: dict[str, str] = {
    "missing": "Este campo es obligatorio.",
    "string_too_short": "El texto es demasiado corto.",
    "string_too_long": "El texto es demasiado largo.",
    "date_from_datetime_parsing": "Ingresa una fecha válida (AAAA-MM-DD).",
    "date_parsing": "Ingresa una fecha válida (AAAA-MM-DD).",
    "int_parsing": "Ingresa un número entero válido.",
    "greater_than_equal": "El valor es menor al mínimo permitido.",
    "less_than_equal": "El valor supera el máximo permitido.",
    "literal_error": "El valor seleccionado no es válido.",
    "extra_forbidden": "Este campo no está permitido.",
}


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
        tipo = str(e.get("type") or "")
        msg = _MENSAJES_VALIDACION.get(tipo) or str(e.get("msg") or "Dato inválido").removeprefix(
            "Value error, "
        )
        campos[campo] = msg
    return _respuesta(400, Codigos.DATOS_INVALIDOS, "Hay datos que no pasan la validación.", campos)


async def _manejar_cambio_concurrente(_: Request, __: StaleDataError) -> JSONResponse:
    return _respuesta(
        409,
        Codigos.CAMBIO_CONCURRENTE,
        "Otra persona cambió este registro; recarga para ver sus cambios.",
    )


def _codigo_mysql(exc: Exception) -> int | None:
    orig = getattr(exc, "orig", None)
    args = getattr(orig, "args", None)
    if args and isinstance(args[0], int):
        return args[0]
    return None


async def _manejar_integridad(peticion: Request, exc: IntegrityError) -> JSONResponse:
    # Red de seguridad [LT 7.4 regla 6]: una violación de restricción única que el
    # servicio no atrapó para dar su mensaje de negocio responde 409 neutro, no 500.
    if _codigo_mysql(exc) == _MYSQL_DUPLICADO:
        return _respuesta(
            409,
            Codigos.YA_EXISTE,
            "Ya existe un registro que choca con este; recarga para ver el estado actual.",
        )
    # Otras violaciones (clave foránea, NOT NULL) son errores de programación.
    return await _manejar_inesperado(peticion, exc)


async def _manejar_operacional(peticion: Request, exc: OperationalError) -> JSONResponse:
    # OperationalError agrupa cosas distintas. Solo son 503 (infraestructura, el
    # usuario reintenta) los códigos conocidos: 1205/1213 ocupado, conexión caída.
    # Cualquier otro (p. ej. 3819 CHECK violado) es un bug -> 500.
    codigo = _codigo_mysql(exc)
    if codigo in _MYSQL_OCUPADO:
        return _respuesta(
            503,
            Codigos.SISTEMA_OCUPADO,
            "El sistema está ocupado; intenta de nuevo en unos segundos.",
        )
    if codigo in _MYSQL_CONEXION:
        _log.warning("la base de datos no responde (codigo=%s)", codigo)
        return _respuesta(
            503,
            Codigos.SERVICIO_NO_DISPONIBLE,
            "El servicio no está disponible por el momento; intenta más tarde.",
        )
    return await _manejar_inesperado(peticion, exc)


async def _manejar_inesperado(peticion: Request, exc: Exception) -> JSONResponse:
    # La traza va al registro del servidor (nivel ERROR), nunca al cliente ni a la
    # bitácora. Todo 500 es un bug: se investiga y, si era previsible, se convierte
    # en una excepción de dominio con su propia prueba.
    _log.exception("error no controlado")
    # El id de la petición: el manejador de 500 corre en el middleware más externo,
    # cuando el contextvar ya se liberó, así que se lee primero de `scope.state`
    # (lo pone `MiddlewareRegistro`), luego de la cabecera y por último del contextvar.
    estado_scope = peticion.scope.get("state") or {}
    rid = (
        estado_scope.get("id_peticion")
        or peticion.headers.get("x-request-id")
        or id_peticion_var.get()
    )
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
    app.add_exception_handler(IntegrityError, _manejar_integridad)  # type: ignore[arg-type]
    app.add_exception_handler(OperationalError, _manejar_operacional)  # type: ignore[arg-type]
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
    "mensaje_seguro",
    "registrar_manejadores_error",
    "url_openapi_docs",
    "url_openapi_esquema",
]
