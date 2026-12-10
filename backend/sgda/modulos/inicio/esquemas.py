"""Esquemas de respuesta del módulo `inicio` [API 4], [F1 T11]."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class AccionBloque(BaseModel):
    texto: str
    ruta: str


class BloquePanel(BaseModel):
    id: str
    titulo: str
    valor: str
    detalle: str | None = None
    tono: Literal["neutro", "atencion", "error", "exito"] = "neutro"
    accion: AccionBloque | None = None


class RespuestaPanel(BaseModel):
    bloques: list[BloquePanel]


class ElementoAviso(BaseModel):
    tipo: str
    id: str
    texto: str
    en: datetime
    ruta: str | None = None


class RespuestaNotificaciones(BaseModel):
    marca: datetime
    elementos: list[ElementoAviso]
    # Cursor temporal (F-1): instante del último aviso de la página cuando hay más; se pide
    # la página anterior con `antes=siguiente`. `None` si no hay más.
    siguiente: datetime | None = None
    # H-7: `True` si algún proveedor de avisos falló; la página va con los avisos que sí se
    # pudieron armar y el cliente debe advertir que la lista puede estar incompleta.
    incompleto: bool = False
