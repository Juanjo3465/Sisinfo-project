"""Servicio de registro y armado del panel y notificaciones [LT 5.4], [API 4].

`inicio` es de nivel 1 y no importa ningún otro módulo: cada módulo de negocio
registra aquí sus proveedores de resumen y avisos al arrancar la aplicación.
"""

from __future__ import annotations

import hashlib
import inspect
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from sgda.core.errores import SinPermiso
from sgda.core.tiempo import ahora_utc
from sgda.modulos.inicio.esquemas import (
    BloquePanel,
    ElementoAviso,
    RespuestaNotificaciones,
    RespuestaPanel,
)

_log = logging.getLogger("sgda.inicio")

ProveedorResumen = Callable[[Session, Any], list[dict[str, Any] | BloquePanel]]
# `(db, usuario, desde)` y, opcionalmente, el cursor del feed: `antes` (paginar hacia atrás)
# y `limite`. Un proveedor que no los declare se llama solo con los tres primeros.
ProveedorAvisos = Callable[..., list[dict[str, Any] | ElementoAviso]]

# Tope por página del feed de avisos (cursor temporal, F-1). Se pide uno más al proveedor
# para saber si hay página siguiente. `LIMITE_AVISOS_MAX` acota lo que el cliente puede pedir.
LIMITE_AVISOS = 50
LIMITE_AVISOS_MAX = 200

_proveedores_resumen: dict[str, list[ProveedorResumen]] = defaultdict(list)
_proveedores_avisos: dict[str, list[ProveedorAvisos]] = defaultdict(list)


def registrar_resumen(rol_base: str, funcion: ProveedorResumen) -> None:
    """Registra un proveedor de bloques de resumen para un rol base (idempotente)."""
    if funcion not in _proveedores_resumen[rol_base]:
        _proveedores_resumen[rol_base].append(funcion)


def registrar_avisos(rol_base: str, funcion: ProveedorAvisos) -> None:
    """Registra un proveedor de avisos periódicos para un rol base (idempotente)."""
    if funcion not in _proveedores_avisos[rol_base]:
        _proveedores_avisos[rol_base].append(funcion)


def limpiar_registros() -> None:
    """Limpia los proveedores registrados (exclusivo para pruebas)."""
    _proveedores_resumen.clear()
    _proveedores_avisos.clear()


def _rol_efectivo(usuario: Any) -> str | None:
    """Rol base si el usuario es líder; si no, su código de rol directo."""
    return getattr(usuario, "rol_base", None) or getattr(usuario, "rol", None)


def construir_panel(db: Session, usuario: Any) -> RespuestaPanel:
    """Ejecuta los proveedores del rol en orden y arma la lista de bloques."""
    rol = _rol_efectivo(usuario)
    bloques: list[BloquePanel] = []
    proveedores = _proveedores_resumen.get(rol or "", [])

    for indice, proveedor in enumerate(proveedores):
        try:
            resultado = proveedor(db, usuario)
            for item in resultado:
                bloque = item if isinstance(item, BloquePanel) else BloquePanel.model_validate(item)
                bloques.append(bloque)
        except Exception:
            _log.exception("Fallo en proveedor de resumen %s para rol %s", indice, rol)
            bloques.append(
                BloquePanel(
                    id=f"inicio.error_bloque_{indice}",
                    titulo="Bloque no disponible",
                    valor="—",
                    detalle="No se pudo cargar este resumen. Intenta más tarde.",
                    tono="error",
                )
            )

    return RespuestaPanel(bloques=bloques)


def _calcular_etag(
    marca: datetime, elementos: list[ElementoAviso], incompleto: bool = False
) -> str:
    huella = hashlib.sha256()
    if elementos:
        huella.update(marca.isoformat().encode())
        for el in elementos:
            huella.update(f"|{el.tipo}:{el.id}".encode())
    else:
        huella.update(b"sin-avisos")
    # H-7: que `incompleto` entre en la huella evita un 304 que oculte el cambio de estado
    # (completo ↔ incompleto) cuando los avisos no cambiaron.
    huella.update(b"|incompleto" if incompleto else b"|completo")
    return f'W/"{huella.hexdigest()[:16]}"'


def _a_utc(instante: datetime) -> datetime:
    if instante.tzinfo is None:
        return instante.replace(tzinfo=UTC)
    return instante.astimezone(UTC)


def _invocar_proveedor_avisos(
    proveedor: ProveedorAvisos,
    db: Session,
    usuario: Any,
    desde: datetime,
    antes: datetime | None,
    limite: int,
) -> list[Any]:
    """Llama al proveedor pasándole `antes`/`limite` solo si los declara, para no romper a
    los que usan la firma `(db, usuario, desde)`."""
    params = inspect.signature(proveedor).parameters
    extra: dict[str, Any] = {}
    if "antes" in params:
        extra["antes"] = antes
    if "limite" in params:
        extra["limite"] = limite
    return proveedor(db, usuario, desde, **extra)


def obtener_notificaciones(
    db: Session,
    usuario: Any,
    desde: datetime | None = None,
    antes: datetime | None = None,
    limite: int = LIMITE_AVISOS,
) -> tuple[RespuestaNotificaciones, str]:
    """Avisos recientes del rol con su ETag. Cursor temporal (F-1): devuelve a lo sumo
    `limite` avisos, del más reciente hacia atrás; si hay más, `siguiente` trae el instante
    del último para pedir la página anterior con `antes=siguiente`. `antes` acota a la
    actividad previa a ese instante."""
    rol = _rol_efectivo(usuario)
    if rol == "admin_ti":
        raise SinPermiso("Administración TI no recibe notificaciones operativas.")

    desde_efectivo = _a_utc(desde) if desde is not None else ahora_utc() - timedelta(hours=24)
    antes_efectivo = _a_utc(antes) if antes is not None else None
    elementos: list[ElementoAviso] = []
    incompleto = False

    for indice, proveedor in enumerate(_proveedores_avisos.get(rol or "", [])):
        try:
            for item in _invocar_proveedor_avisos(
                proveedor, db, usuario, desde_efectivo, antes_efectivo, limite + 1
            ):
                aviso = (
                    item if isinstance(item, ElementoAviso) else ElementoAviso.model_validate(item)
                )
                elementos.append(aviso.model_copy(update={"en": _a_utc(aviso.en)}))
        except Exception:
            # H-7: no se traga el fallo en silencio; el feed queda marcado como incompleto
            # para que el cliente avise que faltan avisos, en vez de parecer vacío o al día.
            incompleto = True
            _log.exception("Fallo en proveedor de avisos %s para rol %s", indice, rol)

    # El cursor es por hito (F-3): un proveedor puede devolver una fila con un hito dentro de
    # la ventana y otro `>= antes` (la fila entra por el primero); aquí se descarta el que no
    # cabe, para no mostrar dos veces el mismo instante entre páginas.
    if antes_efectivo is not None:
        elementos = [e for e in elementos if e.en < antes_efectivo]
    elementos.sort(key=lambda e: e.en, reverse=True)
    hay_mas = len(elementos) > limite
    elementos = elementos[:limite]
    siguiente = elementos[-1].en if hay_mas and elementos else None
    marca = elementos[0].en if elementos else desde_efectivo
    etag = _calcular_etag(marca, elementos, incompleto)

    return (
        RespuestaNotificaciones(
            marca=marca, elementos=elementos, siguiente=siguiente, incompleto=incompleto
        ),
        etag,
    )
