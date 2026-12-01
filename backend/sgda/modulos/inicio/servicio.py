"""Servicio de registro y armado del panel y notificaciones [LT 5.4], [API 4].

`inicio` es de nivel 1 y no importa ningún otro módulo: cada módulo de negocio
registra aquí sus proveedores de resumen y avisos al arrancar la aplicación.
"""

from __future__ import annotations

import hashlib
import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta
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
ProveedorAvisos = Callable[[Session, Any, datetime], list[dict[str, Any] | ElementoAviso]]

_proveedores_resumen: dict[str, list[ProveedorResumen]] = defaultdict(list)
_proveedores_avisos: dict[str, list[ProveedorAvisos]] = defaultdict(list)


def registrar_resumen(rol_base: str, funcion: ProveedorResumen) -> None:
    """Registra un proveedor de bloques de resumen para un rol base."""
    _proveedores_resumen[rol_base].append(funcion)


def registrar_avisos(rol_base: str, funcion: ProveedorAvisos) -> None:
    """Registra un proveedor de avisos periódicos para un rol base."""
    _proveedores_avisos[rol_base].append(funcion)


def limpiar_registros() -> None:
    """Limpia los proveedores registrados (exclusivo para pruebas)."""
    _proveedores_resumen.clear()
    _proveedores_avisos.clear()


def construir_panel(db: Session, usuario: Any) -> RespuestaPanel:
    """Ejecuta los proveedores del rol en orden y arma la lista de bloques."""
    bloques: list[BloquePanel] = []
    proveedores = _proveedores_resumen.get(usuario.rol_base, [])

    for indice, proveedor in enumerate(proveedores):
        try:
            resultado = proveedor(db, usuario)
            for item in resultado:
                bloque = item if isinstance(item, BloquePanel) else BloquePanel.model_validate(item)
                bloques.append(bloque)
        except Exception:
            _log.exception("Fallo en proveedor de resumen %s para rol %s", indice, usuario.rol_base)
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


def _calcular_etag(marca: datetime, elementos: list[ElementoAviso]) -> str:
    huella = hashlib.sha256()
    huella.update(marca.isoformat().encode())
    for el in elementos:
        huella.update(f"|{el.tipo}:{el.id}".encode())
    return f'W/"{huella.hexdigest()[:16]}"'


def obtener_notificaciones(
    db: Session,
    usuario: Any,
    desde: datetime | None = None,
) -> tuple[RespuestaNotificaciones, str]:
    """Obtiene los avisos recientes para el rol y su ETag correspondiente."""
    if usuario.rol_base == "admin_ti":
        raise SinPermiso("Administración TI no recibe notificaciones operativas.")

    desde_efectivo = desde if desde is not None else ahora_utc() - timedelta(hours=24)
    elementos: list[ElementoAviso] = []

    for proveedor in _proveedores_avisos.get(usuario.rol_base, []):
        for item in proveedor(db, usuario, desde_efectivo):
            aviso = item if isinstance(item, ElementoAviso) else ElementoAviso.model_validate(item)
            elementos.append(aviso)

    elementos.sort(key=lambda e: e.en, reverse=True)
    marca = elementos[0].en if elementos else desde_efectivo
    etag = _calcular_etag(marca, elementos)

    return RespuestaNotificaciones(marca=marca, elementos=elementos), etag
