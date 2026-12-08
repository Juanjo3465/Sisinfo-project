from __future__ import annotations

import importlib
from datetime import date, datetime
from typing import Any, Protocol

from sqlalchemy.orm import Session

_FUNCIONES_ENVIOS = ("envio_registrado", "crear_envio_contingencia")


class PuertoEnvios(Protocol):
    def envio_registrado(
        self,
        db: Session,
        *,
        fecha: date,
        franja_id: int,
        seccion_id: int,
        paciente_id: int | None,
    ) -> bool: ...

    def crear_envio_contingencia(
        self,
        db: Session,
        *,
        fecha: date,
        franja_id: int,
        seccion_id: int,
        paciente_id: int | None,
        enviado_en: datetime,
        usuario_id: int,
        fila_carga_id: int,
    ) -> int: ...


_reemplazo: Any = None


def usar_envios(puerto: Any) -> None:
    global _reemplazo
    _reemplazo = puerto


def envios() -> Any | None:
    if _reemplazo is not None:
        return _reemplazo
    try:
        modulo = importlib.import_module("sgda.modulos.envios.servicio")
    except ModuleNotFoundError:
        return None
    if all(callable(getattr(modulo, nombre, None)) for nombre in _FUNCIONES_ENVIOS):
        return modulo
    return None
