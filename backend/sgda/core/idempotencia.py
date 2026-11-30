"""Idempotencia de las acciones POST [API 1.6], [LT 7.4 regla 7], [LT 14], [D7].

Decorador `con_idempotencia` para endpoints de acción. Con la misma
`Idempotency-Key` del mismo usuario, la acción se ejecuta **una sola vez** y las
repeticiones reciben la misma respuesta y el mismo código, sin volver a ejecutar.

Flujo [guía B1 T10]:

1. En una transacción corta **propia** (sesión aparte, no la del caso de uso) se
   reserva la clave en estado «en curso» (fila con `estado_http` NULL). El commit
   inmediato la hace visible a peticiones concurrentes.
2. Si la clave ya existía:
   - otra ruta  -> 400 `datos_invalidos` (D7),
   - en curso   -> 409 `tarea_en_curso` (D7),
   - terminada con éxito -> se devuelve la misma respuesta y el mismo código.
3. Si se reservó, se ejecuta el caso de uso. Si **falla**, se libera la clave
   (para que el reintento vuelva a intentar); si tiene éxito (2xx) se guarda la
   respuesta. La vigencia de 24 h la depura `depurar_tecnicas` (T14).

La clave reservada y la respuesta guardada van en sesiones propias para no
depender de la transacción del caso de uso (que `@caso_de_uso` confirma o
revierte por su cuenta).
"""

from __future__ import annotations

import functools
import inspect
import json
from collections.abc import Callable
from typing import Annotated, Any, get_args, get_origin

from fastapi import Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from starlette.responses import Response

from sgda.core.db import FabricaSesion
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.core.modelos import ClaveIdempotencia
from sgda.core.tiempo import ahora_utc

ENCABEZADO = "Idempotency-Key"

_NOMBRE_CLAVE = "idempotency_key"
_NOMBRE_PETICION = "_idem_peticion"


def _instante() -> Any:
    # Los modelos guardan DATETIME(6) naíf en UTC (sin tzinfo), como el resto.
    return ahora_utc().replace(tzinfo=None)


def _reservar(usuario_id: int, clave: str, ruta: str) -> ClaveIdempotencia | None:
    """Inserta la clave «en curso». Devuelve `None` si la reservó esta petición
    (sigue ella), o la fila existente si la clave ya estaba."""
    with FabricaSesion() as sesion:
        sesion.add(
            ClaveIdempotencia(usuario_id=usuario_id, clave=clave, ruta=ruta, creada_en=_instante())
        )
        try:
            sesion.commit()
            return None
        except IntegrityError:
            sesion.rollback()
    # Ya existía: leerla en una sesión nueva (la anterior quedó inutilizable).
    with FabricaSesion() as sesion:
        return sesion.execute(
            select(ClaveIdempotencia).where(
                ClaveIdempotencia.usuario_id == usuario_id,
                ClaveIdempotencia.clave == clave,
            )
        ).scalar_one_or_none()


def _guardar(usuario_id: int, clave: str, estado_http: int, respuesta: Any) -> None:
    with FabricaSesion() as sesion:
        sesion.execute(
            update(ClaveIdempotencia)
            .where(
                ClaveIdempotencia.usuario_id == usuario_id,
                ClaveIdempotencia.clave == clave,
            )
            .values(estado_http=estado_http, respuesta=respuesta)
        )
        sesion.commit()


def _liberar(usuario_id: int, clave: str) -> None:
    # Solo libera la reserva si sigue «en curso» (no pisa una ya terminada).
    with FabricaSesion() as sesion:
        sesion.execute(
            delete(ClaveIdempotencia).where(
                ClaveIdempotencia.usuario_id == usuario_id,
                ClaveIdempotencia.clave == clave,
                ClaveIdempotencia.estado_http.is_(None),
            )
        )
        sesion.commit()


def _normalizar(resultado: Any, ruta_obj: Any) -> tuple[int, Any]:
    """Código y cuerpo a guardar para el replay."""
    if isinstance(resultado, Response):
        cuerpo = None
        if isinstance(resultado, JSONResponse) and resultado.body:
            cuerpo = json.loads(bytes(resultado.body))
        return resultado.status_code, cuerpo
    # El código de éxito es el declarado en la ruta (p. ej. 201) o 200 por defecto.
    estado = getattr(ruta_obj, "status_code", None) or 200
    return estado, jsonable_encoder(resultado)


def _es_anotacion(parametro: inspect.Parameter, tipo: type) -> bool:
    anotacion = parametro.annotation
    if anotacion is tipo:
        return True
    if get_origin(anotacion) is Annotated:
        return get_args(anotacion)[0] is tipo
    return False


def con_idempotencia[F: Callable[..., Any]](funcion: F) -> F:
    """Hace idempotente un endpoint de acción con `Idempotency-Key` [LT 14].

    El endpoint debe recibir `usuario` (UsuarioActual). La clave de cabecera y la
    petición se inyectan si el endpoint no las declara, así que basta anotar el
    endpoint con este decorador bajo el de la ruta."""
    firma = inspect.signature(funcion)
    params = dict(firma.parameters)

    nombre_clave = _NOMBRE_CLAVE if _NOMBRE_CLAVE in params else None
    nombre_peticion = next((n for n, p in params.items() if _es_anotacion(p, Request)), None)

    inyectar: list[inspect.Parameter] = []
    if nombre_clave is None:
        nombre_clave = _NOMBRE_CLAVE
        inyectar.append(
            inspect.Parameter(
                nombre_clave,
                inspect.Parameter.KEYWORD_ONLY,
                default=None,
                annotation=Annotated[str | None, Header(alias=ENCABEZADO)],
            )
        )
    if nombre_peticion is None:
        nombre_peticion = _NOMBRE_PETICION
        inyectar.append(
            inspect.Parameter(nombre_peticion, inspect.Parameter.KEYWORD_ONLY, annotation=Request)
        )

    @functools.wraps(funcion)
    def envoltura(*args: Any, **kwargs: Any) -> Any:
        clave = kwargs.get(nombre_clave)
        peticion: Request = kwargs.get(nombre_peticion)
        # Los parámetros inyectados no son del endpoint: no se los pasamos.
        for p in inyectar:
            kwargs.pop(p.name, None)

        if not clave:
            raise DatosInvalidos({ENCABEZADO: "Requerido en esta acción."})

        usuario = kwargs.get("usuario")
        if usuario is None:
            raise RuntimeError("con_idempotencia requiere el parámetro 'usuario'.")
        ruta = peticion.url.path

        fila = _reservar(usuario.id, clave, ruta)
        if fila is not None:
            if fila.ruta != ruta:
                raise DatosInvalidos({ENCABEZADO: "Esta clave ya se usó en otra acción."})
            if fila.estado_http is None:
                raise Conflicto(
                    "Esta acción ya está en curso; espera e inténtalo de nuevo.",
                    Codigos.TAREA_EN_CURSO,
                )
            return JSONResponse(content=fila.respuesta, status_code=fila.estado_http)

        try:
            resultado = funcion(*args, **kwargs)
        except Exception:
            _liberar(usuario.id, clave)
            raise

        estado, cuerpo = _normalizar(resultado, peticion.scope.get("route"))
        _guardar(usuario.id, clave, estado, cuerpo)
        return resultado

    if inyectar:
        envoltura.__signature__ = firma.replace(  # type: ignore[attr-defined]
            parameters=[*params.values(), *inyectar]
        )
    return envoltura  # type: ignore[return-value]


__all__ = ["ENCABEZADO", "con_idempotencia"]
