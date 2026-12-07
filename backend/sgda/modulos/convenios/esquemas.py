"""Esquemas Pydantic de entrada/filtros para `convenios` [API 10]."""

from __future__ import annotations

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
