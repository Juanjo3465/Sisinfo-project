"""Esquemas de entrada/salida de `parametros` (Pydantic) [API 6]."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sgda.core.paginacion import FiltrosBase

# --- Periodos [API 6], [MD 6 `periodo`] -----------------------------------------

TipoPeriodo = Literal["mensual", "quincenal", "especial"]
EstadoPeriodo = Literal["abierto", "cerrando", "en_revision", "aprobado"]


class FiltrosPeriodos(FiltrosBase):
    """Filtros de `GET /periodos`: solo los declarados (lista blanca)."""

    estado: EstadoPeriodo | None = None
    desde: date | None = None
    hasta: date | None = None


class PeriodoNuevo(BaseModel):
    """Cuerpo de `POST /periodos` (abrir un periodo)."""

    model_config = ConfigDict(extra="forbid")

    # `tipo` por defecto lo resuelve el servicio con la configuración si no llega.
    tipo: TipoPeriodo | None = None
    desde: date
    hasta: date
    observacion: str | None = Field(default=None, max_length=255)
    nombre: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def _rango_valido(self) -> PeriodoNuevo:
        if self.hasta < self.desde:
            raise ValueError("La fecha de fin no puede ser anterior a la de inicio.")
        return self


class PeriodoSalida(BaseModel):
    """Periodo para `hoteleria` (todos los campos de gestión)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    contrato_id: int
    nombre: str
    tipo: str
    desde: date
    hasta: date
    observacion: str | None
    estado: str
    version: int


class PeriodoSalidaReducida(BaseModel):
    """Periodo para `nutricion` y `docencia`: solo nombre, fechas y estado [API 6]."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    tipo: str
    desde: date
    hasta: date
    estado: str
