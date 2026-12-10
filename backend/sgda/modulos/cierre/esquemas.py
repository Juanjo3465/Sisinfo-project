"""Esquemas de entrada y salida de `cierre` (P9) [API 12]."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import FiltrosBase

# --- Entradas -------------------------------------------------------------------


class CerrarPeriodoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    justificacion: Annotated[str, Field(min_length=1, max_length=500)]


class SeguimientoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    descripcion: Annotated[str, Field(min_length=1, max_length=255)]


class CerrarNovedadEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observacion: Annotated[str, Field(min_length=1, max_length=500)]


class RegistroAjuste(BaseModel):
    model_config = ConfigDict(extra="forbid")
    clase: Literal["dieta", "observacion", "peticion", "envio", "comida_medico"]
    id: int | None = None
    datos: dict | None = None


class AjusteEntradaBase(BaseModel):
    """Cuerpo común de un ajuste [API 12 «Ajustes»]. En `resolver` va sin
    `periodo_id`/`novedad_id` (los pone el servicio)."""

    model_config = ConfigDict(extra="forbid")
    accion: Literal["anadir", "anular", "modificar", "valor"]
    observacion: Annotated[str, Field(min_length=1, max_length=500)]
    concepto: Literal["dieta", "adicional", "menu_medico", "otro"] | None = None
    valor: Decimal | None = None
    registros: list[RegistroAjuste] = Field(default_factory=list)


class AjusteEntrada(AjusteEntradaBase):
    """Cuerpo de `POST /ajustes` (con periodo y novedad opcional)."""

    periodo_id: int
    novedad_id: int | None = None


class AjustePrevisualizarEntrada(AjusteEntradaBase):
    periodo_id: int


class ResolverNovedadEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resultado: Literal["se_paga", "no_se_paga", "informativa"]
    observacion: Annotated[str, Field(min_length=1, max_length=500)]
    ajuste: AjusteEntradaBase | None = None


# --- Filtros de lista -----------------------------------------------------------


class FiltrosNovedades(FiltrosBase):
    periodo_id: int | None = None
    tipo: str | None = None
    momento: Literal["operativa", "cierre"] | None = None
    estado: Literal["abierta", "resuelta_se_paga", "resuelta_no_se_paga", "cerrada"] | None = None
    servicio_id: int | None = None
    desde: date | None = None
    hasta: date | None = None


class FiltrosAjustes(FiltrosBase):
    """Paginación de `GET /periodos/{id}/ajustes` [API 12]."""


# --- Salidas --------------------------------------------------------------------


class NovedadResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    periodo_id: int
    tipo: str
    momento: str
    estado: str
    fecha_servicio: date
    que_paso: str
    valor_en_juego: Decimal
    servicio_id: int | None = None
    cerrada_por_carga_id: int | None = None


__all__ = [
    "AjusteEntrada",
    "AjusteEntradaBase",
    "AjustePrevisualizarEntrada",
    "CerrarNovedadEntrada",
    "CerrarPeriodoEntrada",
    "FiltrosAjustes",
    "FiltrosNovedades",
    "NovedadResumen",
    "RegistroAjuste",
    "ResolverNovedadEntrada",
    "SeguimientoEntrada",
]
