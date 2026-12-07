"""Esquemas Pydantic de entrada/filtros para `convenios` [API 10]."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import FiltrosBase, RangoFechas


class FiltrosConvenios(FiltrosBase):
    """Lista blanca de filtros para `GET /convenios` [API 10]."""

    mes: str = Field(..., min_length=7, max_length=10)
    estado: Literal["vigente", "terminado"] | None = None
    servicio_medico_id: int | None = Field(default=None, ge=1)
    tipo_menu: Literal["normal", "vegetariano"] | None = None


class FiltrosCambiosConvenio(FiltrosBase, RangoFechas):
    """Lista blanca de filtros para `GET /convenios/cambios` [API 10]."""

    mes: str | None = Field(default=None, min_length=7, max_length=10)
    cambio: (
        Literal[
            "creado",
            "cupos",
            "fechas_especiales",
            "tipo_menu",
            "servicio",
            "observaciones",
            "terminado",
        ]
        | None
    ) = None
    origen: Literal["formulario", "excel"] | None = None


class FiltrosFestivos(BaseModel):
    """Lista blanca de filtros para `GET /festivos` [API 10]."""

    model_config = ConfigDict(extra="forbid")

    anio: int = Field(..., ge=2000, le=2100)
    incluir_inactivos: bool = False


# --- Entradas de escritura [API 10], [guía P6 T2] -------------------------------


class CupoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    franja_id: int = Field(ge=1)
    cantidad: int = Field(ge=0, le=31)


class FechaEspecialEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha: date
    franja_id: int | None = Field(default=None, ge=1)


class ConvenioCrear(BaseModel):
    """Entrada de `POST /convenios` (solo líder de Docencia) [API 10]."""

    model_config = ConfigDict(extra="forbid")

    documento: str = Field(min_length=1, max_length=20)
    nombre_completo: str = Field(min_length=1, max_length=120)
    mes: str = Field(min_length=7, max_length=10)
    servicio_medico_id: int | None = Field(default=None, ge=1)
    servicio_medico: str | None = Field(default=None, max_length=120)
    tipo_menu: Literal["normal", "vegetariano"] = "normal"
    cupos: list[CupoEntrada] = Field(default_factory=list)
    fechas_especiales: list[FechaEspecialEntrada] = Field(default_factory=list)
    observaciones: str | None = Field(default=None, max_length=1000)
    motivo: str = Field(min_length=3, max_length=255)


class ConvenioEditar(BaseModel):
    """Entrada de `PATCH /convenios/{id}` (con `version` y `motivo`) [API 10]."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    servicio_medico_id: int | None = Field(default=None, ge=1)
    servicio_medico: str | None = Field(default=None, max_length=120)
    tipo_menu: Literal["normal", "vegetariano"] | None = None
    cupos: list[CupoEntrada] | None = None
    fechas_especiales: list[FechaEspecialEntrada] | None = None
    observaciones: str | None = Field(default=None, max_length=1000)
    motivo: str = Field(min_length=3, max_length=255)


class MotivoEntrada(BaseModel):
    """Entrada con `motivo` obligatorio para acciones (`/terminar`, `/deshabilitar`)."""

    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(min_length=3, max_length=255)


class FestivoCrear(BaseModel):
    """Entrada de `POST /festivos` (crea, reactiva o corrige nombre; fecha inmutable) [D3]."""

    model_config = ConfigDict(extra="forbid")

    fecha: date
    nombre: str = Field(min_length=2, max_length=80)
    motivo: str = Field(min_length=3, max_length=255)
