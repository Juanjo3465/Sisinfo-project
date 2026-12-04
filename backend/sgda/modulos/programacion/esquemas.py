from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sgda.core.paginacion import FiltrosBase


class PrioridadSeccion(BaseModel):
    id: int
    codigo: str
    nombre: str
    orden: int
    activo: bool


class SeccionSalida(BaseModel):
    id: int
    codigo: str
    nombre: str
    prioridad: PrioridadSeccion | None
    asignada_a_mano: bool


class ServicioSalida(BaseModel):
    id: int
    piso: int
    nombre: str
    secciones: list[SeccionSalida]


class AreaSalida(BaseModel):
    id: int
    codigo: str
    nombre: str
    servicios: list[ServicioSalida]


class RespuestaServicios(BaseModel):
    areas: list[AreaSalida]


TipoEquivalencia = Literal["dieta", "derivacion", "adicional", "franja"]


def _sin_espacios_extremos(valor: object) -> object:
    return valor.strip() if isinstance(valor, str) else valor


class FiltrosEquivalencias(FiltrosBase):
    tipo: TipoEquivalencia | None = None
    activa: bool | None = None


class EquivalenciaNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: TipoEquivalencia
    texto: str = Field(min_length=1, max_length=255)
    menu_dieta_id: int | None = Field(default=None, ge=1)
    franja_id: int | None = Field(default=None, ge=1)

    @field_validator("texto", mode="before")
    @classmethod
    def _limpiar_texto(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


class EquivalenciaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_dieta_id: int | None = Field(default=None, ge=1)
    franja_id: int | None = Field(default=None, ge=1)
    activa: bool | None = None
    motivo: str = Field(min_length=3, max_length=255)
    version: int = Field(ge=1)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar_motivo(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


class EquivalenciaSalida(BaseModel):
    id: int
    tipo: TipoEquivalencia
    texto: str
    texto_normalizado: str
    menu_dieta_id: int | None
    franja_id: int | None
    activa: bool
    creada_por: int
    creada_en: datetime
    version: int
