"""Esquemas de entrada/salida de `parametros` (Pydantic) [API 6]."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sgda.core.paginacion import FiltrosBase

# Dinero de entrada/salida como str para no perder precisión en JSON (Pydantic lo
# convierte a Decimal); los totales y presupuestos van con 2 decimales [API 1.1].
Dinero = Decimal


# --- Contrato y vigencias [API 6], [MD 6 `contrato`, `vigencia_presupuestal`] ----


class VigenciaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anio: int = Field(ge=2000, le=2100)
    valor: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    motivo: str = Field(min_length=1, max_length=255)


class ContratoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: str = Field(min_length=1, max_length=40)
    contratista: str = Field(min_length=1, max_length=120)
    nombre: str = Field(min_length=1, max_length=120)
    vigente_desde: date
    vigente_hasta: date
    valor_total: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    vigencias: list[VigenciaEntrada] = Field(default_factory=list)
    # Si viene, copia catálogo, costos, franjas, horarios, reglas e impuestos (D1).
    copiar_de: int | None = None

    @model_validator(mode="after")
    def _rango_valido(self) -> ContratoNuevo:
        if self.vigente_hasta < self.vigente_desde:
            raise ValueError("La vigencia de fin no puede ser anterior a la de inicio.")
        return self


class VigenciaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anio: int = Field(ge=2000, le=2100)
    valor: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    motivo: str = Field(min_length=1, max_length=255)


class ContratoEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: str | None = Field(default=None, min_length=1, max_length=40)
    contratista: str | None = Field(default=None, min_length=1, max_length=120)
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    vigente_desde: date | None = None
    vigente_hasta: date | None = None
    valor_total: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    vigencias: list[VigenciaEditar] | None = None
    motivo: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)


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
