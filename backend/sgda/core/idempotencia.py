"""Idempotencia de las acciones POST [API 1.6], [LT 7.4 regla 7], [LT 14], [D7].

Decorador `con_idempotencia` para endpoints de acción. Con la misma
`Idempotency-Key` del mismo usuario, la acción se ejecuta **una sola vez** y las
repeticiones reciben la misma respuesta y el mismo código, sin volver a ejecutar.

Identidad de una clave: `usuario + clave` (restricción única de la tabla) y, como
validación, el **método + ruta** y una **huella del cuerpo** (SHA-256). Si la misma
clave llega con otra acción o con otros datos, es un error del cliente (D7, 400),
no un replay silencioso.

Flujo [guía B1 T10]:

1. En una transacción corta **propia** (sesión aparte, no la del caso de uso) se
   reserva la clave en estado «en curso» (fila con `estado_http` NULL). La atomicidad
   se apoya en la restricción única y el error de duplicado, no en «consultar y luego
   insertar»: dos peticiones concurrentes solo pueden reservar una.
2. Si la clave ya existía:
   - otra ruta/método o distinto cuerpo -> 400 `datos_invalidos` (D7);
   - «en curso» y reciente -> 409 `tarea_en_curso`;
   - «en curso» pero **huérfana** (el proceso murió; más de `EN_CURSO_VENCE`) -> se
     retoma y se ejecuta de nuevo (la limpieza de la tabla la hace `depurar_tecnicas`,
     T14);
   - terminada con éxito -> se devuelve la misma respuesta y el mismo código.
3. Si se reservó (o se retomó), se ejecuta el caso de uso. Si **falla** (excepción o
   respuesta >= 400) se libera la clave para que el reintento vuelva a intentar; solo
   se cachean respuestas **2xx**. La vigencia de 24 h la depura `depurar_tecnicas` (T14).

Limitación conocida: la respuesta se guarda en una sesión aparte **después** de que
el caso de uso confirmó. Hay una ventana (efecto hecho, respuesta sin guardar) en la
que un corte dejaría la clave «en curso»; se recupera por el vencimiento de huérfana
y la limpieza de T14. Guardarla en la misma transacción del caso de uso exigiría que
la escritura de idempotencia viviera dentro de ese caso de uso (cambio de diseño que
no entra en B1).
"""

from __future__ import annotations

import functools
import hashlib
import inspect
import json
import logging
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Annotated, Any, get_args, get_origin

from fastapi import Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from starlette.datastructures import UploadFile
from starlette.responses import Response

from sgda.core.db import FabricaSesion
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.core.modelos import ClaveIdempotencia
from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.idempotencia")

ENCABEZADO = "Idempotency-Key"

# Una reserva «en curso» más vieja que esto se considera huérfana (proceso caído) y
# se puede retomar. Las acciones síncronas son rápidas; lo pesado va a trabajos (202),
# así que este margen no pisa una acción que de verdad siga corriendo.
EN_CURSO_VENCE = timedelta(minutes=5)

# Tope del cuerpo que se guarda para el replay (la tabla no debe engordar con cuerpos
# enormes). Las respuestas de acción son pequeñas (ids, estado).
MAX_CUERPO_BYTES = 64 * 1024
_CUERPO_GRANDE = {"_idempotencia": "respuesta demasiado grande; vuelve a consultar"}

# La clave la genera el frontend (un UUID). Se valida para no llenar la tabla de
# basura: longitud acotada (cabe en la columna) y un alfabeto seguro.
_RE_CLAVE = re.compile(r"^[A-Za-z0-9._\-]{8,80}$")

_NOMBRE_CLAVE = "idempotency_key"
_NOMBRE_PETICION = "_idem_peticion"


def _instante() -> Any:
    # Los modelos guardan DATETIME(6) naíf en UTC (sin tzinfo), como el resto.
    return ahora_utc().replace(tzinfo=None)


def _huella_archivo(archivo: UploadFile) -> dict[str, Any]:
    huella = hashlib.sha256()
    tamano = 0
    f = archivo.file
    f.seek(0)
    try:
        while True:
            bloque = f.read(64 * 1024)
            if not bloque:
                break
            tamano += len(bloque)
            huella.update(bloque)
    finally:
        f.seek(0)
    return {
        "nombre": archivo.filename or "",
        "tamano": tamano,
        "sha256": huella.hexdigest(),
    }


def _huella_cuerpo(peticion: Request, kwargs: dict[str, Any] | None = None) -> str:
    # El cuerpo ya lo leyó FastAPI para armar los parámetros; queda cacheado en la
    # petición. SHA-256 sobre esos bytes: misma clave con otro cuerpo -> otra huella.
    cuerpo = getattr(peticion, "_body", b"") or b""
    if cuerpo:
        return hashlib.sha256(cuerpo).hexdigest()

    tipo_contenido = (peticion.headers.get("content-type") or "").lower()
    if "multipart/form-data" in tipo_contenido:
        campos: list[tuple[str, str]] = []
        archivos: list[tuple[str, dict[str, Any]]] = []
        formulario = getattr(peticion, "_form", None)
        if formulario is not None:
            pares = list(formulario.multi_items())
        elif kwargs:
            pares = [(k, v) for k, v in kwargs.items() if k != "usuario" and v is not None]
        else:
            pares = []

        for clave, valor in pares:
            if isinstance(valor, UploadFile):
                archivos.append((clave, _huella_archivo(valor)))
            else:
                campos.append((clave, str(valor)))

        campos.sort()
        archivos.sort(key=lambda par: (par[0], par[1]["nombre"], par[1]["sha256"]))
        resumen = json.dumps(
            {"campos": campos, "archivos": archivos},
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(resumen).hexdigest()

    return hashlib.sha256(b"").hexdigest()


def _reservar(usuario_id: int, clave: str, ruta: str, huella: str) -> ClaveIdempotencia | None:
    """Inserta la clave «en curso». Devuelve `None` si la reservó esta petición
    (sigue ella), o la fila existente si la clave ya estaba. La atomicidad la da la
    restricción única `usuario+clave` más el error de duplicado."""
    with FabricaSesion() as sesion:
        sesion.add(
            ClaveIdempotencia(
                usuario_id=usuario_id,
                clave=clave,
                ruta=ruta,
                huella=huella,
                creada_en=_instante(),
            )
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


def _retomar(usuario_id: int, clave: str, limite: Any) -> bool:
    """Retoma una reserva huérfana (en curso y más vieja que `limite`). Devuelve
    True si esta petición la tomó. La condición en el UPDATE evita que dos retomen
    la misma (el bloqueo de fila de MySQL serializa; solo una ve `creada_en<=limite`)."""
    with FabricaSesion() as sesion:
        resultado = sesion.execute(
            update(ClaveIdempotencia)
            .where(
                ClaveIdempotencia.usuario_id == usuario_id,
                ClaveIdempotencia.clave == clave,
                ClaveIdempotencia.estado_http.is_(None),
                ClaveIdempotencia.creada_en <= limite,
            )
            .values(creada_en=_instante())
        )
        sesion.commit()
        return resultado.rowcount == 1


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


def _acotar(cuerpo: Any) -> Any:
    """Si el cuerpo a guardar supera el tope, se reemplaza por un marcador (la tabla
    no guarda cuerpos enormes); el replay devolverá el marcador con el mismo código."""
    try:
        grande = len(json.dumps(cuerpo).encode("utf-8")) > MAX_CUERPO_BYTES
    except (TypeError, ValueError):
        grande = True
    if grande:
        _log.warning("respuesta idempotente demasiado grande; se guarda un marcador")
        return _CUERPO_GRANDE
    return cuerpo


def _normalizar(resultado: Any, ruta_obj: Any) -> tuple[int, Any]:
    """Código y cuerpo a guardar para el replay."""
    if isinstance(resultado, Response):
        cuerpo = None
        if isinstance(resultado, JSONResponse) and resultado.body:
            cuerpo = json.loads(bytes(resultado.body))
        return resultado.status_code, _acotar(cuerpo)
    # El código de éxito es el declarado en la ruta (p. ej. 201) o 200 por defecto.
    estado = getattr(ruta_obj, "status_code", None) or 200
    return estado, _acotar(jsonable_encoder(resultado))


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
        if not _RE_CLAVE.match(clave):
            raise DatosInvalidos({ENCABEZADO: "Formato inválido (8 a 80 caracteres)."})

        usuario = kwargs.get("usuario")
        if usuario is None:
            raise RuntimeError("con_idempotencia requiere el parámetro 'usuario'.")
        ruta = f"{peticion.method} {peticion.url.path}"
        huella = _huella_cuerpo(peticion, kwargs)

        fila = _reservar(usuario.id, clave, ruta, huella)
        reservada = fila is None
        if not reservada:
            if fila.ruta != ruta:
                raise DatosInvalidos({ENCABEZADO: "Esta clave ya se usó en otra acción."})
            if fila.huella != huella:
                raise DatosInvalidos({ENCABEZADO: "Esta clave ya se usó con otros datos."})
            if fila.estado_http is not None:
                return JSONResponse(content=fila.respuesta, status_code=fila.estado_http)
            # En curso: si es huérfana (proceso caído) se retoma; si no, 409.
            huerfana = fila.creada_en <= _instante() - EN_CURSO_VENCE
            if not (huerfana and _retomar(usuario.id, clave, _instante() - EN_CURSO_VENCE)):
                raise Conflicto(
                    "Esta acción ya está en curso; espera e inténtalo de nuevo.",
                    Codigos.TAREA_EN_CURSO,
                )

        try:
            resultado = funcion(*args, **kwargs)
        except Exception:
            _liberar(usuario.id, clave)
            raise

        estado, cuerpo = _normalizar(resultado, peticion.scope.get("route"))
        if estado >= 400:  # solo se cachea el éxito; un 4xx/5xx libera la clave
            _liberar(usuario.id, clave)
        else:
            _guardar(usuario.id, clave, estado, cuerpo)
        return resultado

    if inyectar:
        envoltura.__signature__ = firma.replace(  # type: ignore[attr-defined]
            parameters=[*params.values(), *inyectar]
        )
    envoltura._sgda_con_idempotencia = True  # type: ignore[attr-defined]
    return envoltura  # type: ignore[return-value]


__all__ = ["ENCABEZADO", "con_idempotencia"]
