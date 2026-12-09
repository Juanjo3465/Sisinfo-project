"""Cuerpos de `POST /envios` [API 9]. `extra="forbid"`: un campo desconocido responde 400."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import FiltrosBase, RangoFechas


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ElementoEnvio(_Base):
    clase: Literal["dieta", "observacion", "peticion"]
    id: int


class EnvioSeccion(_Base):
    """Confirma lo pendiente de una sección en una franja (dietas, observaciones y peticiones)."""

    modo: Literal["seccion"]
    fecha: date
    franja_id: int
    seccion_id: int


class EnvioIndividual(_Base):
    """Confirma elementos concretos, todos de la misma fecha, franja y piso (D1)."""

    modo: Literal["individual"]
    fecha: date
    franja_id: int
    elementos: list[ElementoEnvio] = Field(min_length=1, max_length=500)


EnvioNuevo = Annotated[EnvioSeccion | EnvioIndividual, Field(discriminator="modo")]


class MarcaEntregaNueva(_Base):
    """Cuerpo de `POST /marcas-entrega` [API 9]. `justificacion` vacía responde 400 en dominio."""

    marca: Literal["no_elaborada", "no_entregada"]
    clase: Literal["dieta", "observacion", "peticion"]
    id: int
    justificacion: str = Field(default="", max_length=500)


class FiltrosEnvios(FiltrosBase, RangoFechas):
    """Lista blanca de `GET /envios` [API 9]; un filtro desconocido responde 400."""

    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    modo: Literal["seccion", "individual"] | None = None
    origen: Literal["sistema", "contingencia"] | None = None
    tardio: bool | None = None
