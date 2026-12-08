"""Esquemas Pydantic de `consumos_medicos` [API 11], [LT 9.4]."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import (
    TAMANO_MAXIMO,
    TAMANO_POR_DEFECTO,
    FiltrosBase,
    RangoFechas,
)

EstadoConvenioLiteral = Literal["dentro", "sin_convenio", "sobre_limite", "fuera_de_fecha"]
OrigenComidaLiteral = Literal["sistema", "contingencia"]


class FiltrosMedicos(BaseModel):
    """Filtros de `GET /medicos?q=` (lista blanca)."""

    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(default=None, max_length=60)
    mes: str | None = Field(default=None, max_length=10)
    limite: int = Field(default=30, ge=1, le=100)


class FiltrosComidas(FiltrosBase, RangoFechas):
    """Filtros de `GET /comidas-medicos` [API 11]."""

    medico_id: int | None = Field(default=None, ge=1)
    franja_id: int | None = Field(default=None, ge=1)
    origen: OrigenComidaLiteral | None = None
    estado_convenio: EstadoConvenioLiteral | None = None
    menu_de_convenio: bool | None = None
    con_marcacion: bool | None = None
    liquidable: bool | None = None


class FiltrosComidasMedico(RangoFechas):
    """Filtros de `GET /medicos/{id}/comidas` [API 11] (sin `q`: ya filtra por médico)."""

    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=TAMANO_POR_DEFECTO, ge=1, le=TAMANO_MAXIMO)
    origen: OrigenComidaLiteral | None = None

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


class FiltrosMarcaciones(FiltrosBase, RangoFechas):
    """Filtros de `GET /marcaciones` [API 11]."""

    medico_id: int | None = Field(default=None, ge=1)
    con_comida: bool | None = None


class ComidaMedicoCrear(BaseModel):
    """Entrada de `POST /comidas-medicos` [API 11]."""

    model_config = ConfigDict(extra="forbid")

    medico_id: int = Field(ge=1)
    fecha: date
    franja_id: int = Field(ge=1)
    menu_dieta_id: int | None = Field(default=None, ge=1)


class ComidaMedicoEditar(BaseModel):
    """Entrada de `PATCH /comidas-medicos/{id}` [API 11]. Exige `version` y `motivo`."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    motivo: str = Field(min_length=3, max_length=255)
    medico_id: int | None = Field(default=None, ge=1)
    fecha: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    menu_dieta_id: int | None = Field(default=None, ge=1)
