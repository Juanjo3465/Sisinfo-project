from __future__ import annotations

from datetime import date, datetime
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
    version: int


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


TipoCriterio = Literal["edad", "seccion"]


class SeccionDelCriterio(BaseModel):
    id: int
    codigo: str
    nombre: str
    asignada_a_mano: bool
    version: int


class CriterioSalida(BaseModel):
    id: int
    codigo: str
    nombre: str
    tipo: TipoCriterio
    edad_menor_que: int | None
    edad_desde: int | None
    patron_nombre: str | None
    orden: int
    activo: bool
    version: int
    secciones: list[SeccionDelCriterio]


class RespuestaCriterios(BaseModel):
    criterios: list[CriterioSalida]


class CriterioNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1, max_length=60)
    patron_nombre: str | None = Field(default=None, min_length=1, max_length=60)
    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("nombre", "patron_nombre", "motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


class CriterioEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=1, max_length=60)
    patron_nombre: str | None = Field(default=None, min_length=1, max_length=60)
    activo: bool | None = None
    motivo: str = Field(min_length=3, max_length=255)
    version: int = Field(ge=1)

    @field_validator("nombre", "patron_nombre", "motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


class OrdenCriterios(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=1, max_length=100)
    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


class SeccionEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterio_prioridad_id: int | None = Field(ge=1)
    motivo: str = Field(min_length=3, max_length=255)
    version: int = Field(ge=1)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


EstadoVersion = Literal["vigente", "definitiva", "reemplazada", "retirada"]


class FiltrosVersiones(FiltrosBase):
    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    estado: EstadoVersion | None = None
    tardia: bool | None = None


class ConsultaBorrador(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha: date
    franja_id: int = Field(ge=1)


class RetiroVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)


EstadoDieta = Literal[
    "programada", "reemplazada", "cancelada", "enviada", "no_elaborada", "no_entregada"
]


class FiltrosProgramacion(FiltrosBase):
    fecha: date
    franja_id: int = Field(ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    prioritaria: bool | None = None
    con_cambios: bool = False
    con_extras: bool = False


class FiltrosDietas(FiltrosBase):
    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    estado: EstadoDieta | None = None
    prioritaria: bool | None = None
    criterio_prioridad_id: int | None = Field(default=None, ge=1)


class FiltrosPacientes(FiltrosBase):
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)


class FiltrosConsumos(FiltrosBase):
    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)


class CancelacionDieta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar(cls, v: object) -> object:
        return _sin_espacios_extremos(v)
