"""Filtros de consulta de `liquidacion` [API 13]. Lista blanca: un filtro no declarado
produce 400 `filtro_no_permitido` (`extra="forbid"`)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import (
    TAMANO_MAXIMO,
    TAMANO_POR_DEFECTO,
    RangoFechasAgrupado,
)

ConceptoLiteral = Literal["dieta", "adicional", "menu_medico"]
SubcategoriaLiteral = Literal[
    "hospitalizacion", "urgencias", "observacion", "producto", "dieta_adicional", "comida_medico"
]
SolicitanteLiteral = Literal["dinamica", "nutricion", "enfermeria", "contingencia", "hoteleria"]
OrigenLiteral = Literal["sistema", "contingencia", "ajuste"]


class FiltrosLiquidacion(RangoFechasAgrupado):
    """`GET /liquidacion`: rango de hasta 366 días, hasta 2 dimensiones y filtros."""

    agrupar_por: str | None = Field(default=None, max_length=120)
    concepto: ConceptoLiteral | None = None
    area_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    franja_id: int | None = Field(default=None, ge=1)
    solicitante: SolicitanteLiteral | None = None
    incluir_no_liquidable: bool = False


class FiltrosServiciosPrestados(RangoFechasAgrupado):
    """`GET /servicios-prestados`: detalle paginado de lo servido."""

    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=TAMANO_POR_DEFECTO, ge=1, le=TAMANO_MAXIMO)
    concepto: ConceptoLiteral | None = None
    subcategoria: SubcategoriaLiteral | None = None
    area_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    especialidad_id: int | None = Field(default=None, ge=1)
    franja_id: int | None = Field(default=None, ge=1)
    solicitante: SolicitanteLiteral | None = None
    liquidable: bool | None = None
    origen: OrigenLiteral | None = None

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


PlantillaLiteral = Literal["factura", "matriz"]
FormatoLiteral = Literal["xlsx"]


class FiltrosExportacionPeriodo(BaseModel):
    """`GET /periodos/{id}/liquidacion/exportar`."""

    model_config = ConfigDict(extra="forbid")

    formato: FormatoLiteral = "xlsx"
    plantilla: PlantillaLiteral = "factura"


class FiltrosExportacionRango(RangoFechasAgrupado):
    """`GET /liquidacion/exportar`: el rango de la consulta, hasta 366 días."""

    formato: FormatoLiteral = "xlsx"
    plantilla: PlantillaLiteral = "factura"
