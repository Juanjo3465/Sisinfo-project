"""Filtros de los reportes de P11 [API 14], [API 1.5], [guía P11 §2 regla 7]."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sgda.core.errores import DatosInvalidos
from sgda.core.paginacion import (
    TAMANO_MAXIMO,
    TAMANO_POR_DEFECTO,
    FiltrosBase,
    RangoFechas,
    RangoFechasAgrupado,
)
from sgda.modulos.reportes.exportacion import FormatoExportacion


def _rechazar_periodo_con_fechas(datos: Any) -> Any:
    if isinstance(datos, dict) and datos.get("periodo_id") is not None:
        juntos = [c for c in ("desde", "hasta") if datos.get(c) is not None]
        if juntos:
            raise DatosInvalidos(
                dict.fromkeys(juntos, "No se combina con 'periodo_id'."),
                "Use 'periodo_id' o un rango de fechas, no los dos.",
            )
    return datos


class FiltrosReportes(RangoFechasAgrupado):
    """`periodo_id` **o** un rango `desde`..`hasta` (tope 366 días, CL-07). Lista
    blanca: cualquier otro filtro da 400 `filtro_no_permitido`. Sin `periodo_id` ni
    fechas, el rango es el de por defecto de [API 1.5] (últimos 15 días)."""

    periodo_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="before")
    @classmethod
    def _periodo_o_rango(cls, datos: Any) -> Any:
        return _rechazar_periodo_con_fechas(datos)


class FiltrosExportarDesempeno(FiltrosReportes):
    """`GET /reportes/desempeno/exportar`: los filtros del reporte más `formato`."""

    formato: FormatoExportacion


class FiltrosHistorial(RangoFechasAgrupado):
    """`GET /reportes` [API 14]: `tipo`, `periodo_id`, `desde`, `hasta`, `pagina`,
    `tamano`. Con `periodo_id` no se filtra por fechas (y no se combinan)."""

    tipo: Literal["liquidacion", "desempeno"] | None = None
    periodo_id: int | None = Field(default=None, ge=1)
    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=TAMANO_POR_DEFECTO, ge=1, le=TAMANO_MAXIMO)

    @model_validator(mode="before")
    @classmethod
    def _periodo_o_rango(cls, datos: Any) -> Any:
        return _rechazar_periodo_con_fechas(datos)

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


# --- Filtros de las listas de [API 16] para `…/exportar` -------------------------
#
# `reportes` solo puede importar el `servicio` de otro módulo (import-linter), no sus
# `esquemas`. Por eso cada exportación declara aquí un **espejo** de la lista blanca
# del `GET` que exporta (mismos campos, tipos, valores por defecto y validaciones) y
# lo pasa tal cual al servicio del dueño. `pruebas/modulos/reportes/
# test_listas_exportar.py` compara cada espejo con la clase del dueño y falla si se
# separan. Las de P4, P5 y P9 siguen el contrato de su rama o de [API 9].


class _ConFormato(BaseModel):
    """Mezcla: el `formato` de toda exportación (`xlsx` o `pdf`)."""

    formato: FormatoExportacion


class EspejoDietas(FiltrosBase):
    """`GET /dietas-programadas` (P3, `FiltrosDietas`)."""

    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    estado: (
        Literal["programada", "reemplazada", "cancelada", "enviada", "no_elaborada", "no_entregada"]
        | None
    ) = None
    prioritaria: bool | None = None
    criterio_prioridad_id: int | None = Field(default=None, ge=1)


class EspejoVersiones(FiltrosBase):
    """`GET /versiones-programacion` (P3, `FiltrosVersiones`)."""

    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    estado: Literal["vigente", "definitiva", "reemplazada", "retirada"] | None = None
    tardia: bool | None = None


class EspejoConsumos(FiltrosBase):
    """`GET /pacientes/{id}/consumos` (P3, `FiltrosConsumos`)."""

    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)


TipoCarga = Literal[
    "dinamica_hospitalizacion",
    "dinamica_urgencias",
    "censo_hospitalizacion",
    "censo_urgencias",
    "convenios",
    "biometrico",
    "contingencia",
]


class EspejoCargas(FiltrosBase):
    """`GET /cargas` (B2/P8, `FiltrosCargas`), con sus validaciones."""

    tipo: TipoCarga | None = None
    tipos: str | None = None
    estado: (
        Literal[
            "validando",
            "rechazada",
            "por_corregir",
            "lista",
            "aplicando",
            "incluida",
            "publicada",
            "descartada",
        ]
        | None
    ) = None
    periodo_id: int | None = Field(default=None, ge=1)
    fecha_servicio: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    tardia: bool | None = None
    desde: date | None = None
    hasta: date | None = None

    @field_validator("tipos")
    @classmethod
    def _validar_tipos(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        partes = [p.strip() for p in valor.split(",") if p.strip()]
        if not partes:
            return None
        invalidos = [p for p in partes if p not in get_args(TipoCarga)]
        if invalidos:
            raise ValueError(f"Tipo de carga no válido: {invalidos[0]}")
        return ",".join(partes)

    @property
    def lista_tipos(self) -> tuple[str, ...] | None:
        if not self.tipos:
            return None
        return tuple(p for p in self.tipos.split(",") if p)

    @model_validator(mode="after")
    def _rango(self) -> EspejoCargas:
        fijado = self.fecha_servicio is not None or self.periodo_id is not None
        if self.desde is None and self.hasta is None and fijado:
            return self
        rango = RangoFechas(desde=self.desde, hasta=self.hasta)
        self.desde, self.hasta = rango.desde, rango.hasta
        return self


class EspejoCambiosConvenio(FiltrosBase, RangoFechas):
    """`GET /convenios/cambios` (P6, `FiltrosCambiosConvenio`)."""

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


class EspejoComidasMedico(RangoFechas):
    """`GET /medicos/{id}/comidas` (P7, `FiltrosComidasMedico`)."""

    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=TAMANO_POR_DEFECTO, ge=1, le=TAMANO_MAXIMO)
    origen: Literal["sistema", "contingencia"] | None = None

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


class EspejoCambiosUsuarios(FiltrosBase, RangoFechas):
    """`GET /usuarios/cambios` (P1, `FiltrosCambiosUsuarios`)."""

    accion: (
        Literal[
            "creacion",
            "edicion",
            "cambio_de_rol",
            "cambio_de_permisos",
            "desactivacion",
            "reactivacion",
            "restablecimiento",
        ]
        | None
    ) = None


class EspejoPeticiones(FiltrosBase, RangoFechas):
    """`GET /peticiones-extra` (P4, `FiltrosPeticiones` de `paquete/p4`)."""

    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    estado: Literal["registrada", "enviada", "cancelada", "no_elaborada", "no_entregada"] | None = (
        None
    )
    es_dieta: bool | None = None
    entrega_tipo: Literal["ahora", "franja", "hora"] | None = None


class EspejoEnvios(FiltrosBase, RangoFechas):
    """`GET /envios` (P5, sin código aún: filtros de [API 9] y `envio` de [MD])."""

    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    modo: Literal["seccion", "individual"] | None = None
    origen: Literal["sistema", "contingencia"] | None = None
    tardio: bool | None = None


class EspejoNovedades(FiltrosBase):
    """`GET /novedades` (P9, `FiltrosNovedades` de `paquete/p9`)."""

    periodo_id: int | None = None
    tipo: str | None = None
    momento: Literal["operativa", "cierre"] | None = None
    estado: Literal["abierta", "resuelta_se_paga", "resuelta_no_se_paga", "cerrada"] | None = None
    servicio_id: int | None = None
    desde: date | None = None
    hasta: date | None = None


class EspejoAjustes(BaseModel):
    """`GET /periodos/{id}/ajustes` (P9): sin filtros ni paginación."""

    model_config = ConfigDict(extra="forbid")


class ExportarDietas(EspejoDietas, _ConFormato): ...


class ExportarVersiones(EspejoVersiones, _ConFormato): ...


class ExportarConsumos(EspejoConsumos, _ConFormato): ...


class ExportarCargas(EspejoCargas, _ConFormato): ...


class ExportarCambiosConvenio(EspejoCambiosConvenio, _ConFormato): ...


class ExportarComidasMedico(EspejoComidasMedico, _ConFormato): ...


class ExportarCambiosUsuarios(EspejoCambiosUsuarios, _ConFormato): ...


class ExportarPeticiones(EspejoPeticiones, _ConFormato): ...


class ExportarEnvios(EspejoEnvios, _ConFormato): ...


class ExportarNovedades(EspejoNovedades, _ConFormato): ...


class ExportarAjustes(EspejoAjustes, _ConFormato): ...


class ExportarHistorial(FiltrosHistorial, _ConFormato): ...


class ExportarPorDespachar(BaseModel):
    """`GET /programacion/exportar?formato=pdf` [API 7]: la guía del carro de una
    franja. Solo PDF (CL-08)."""

    model_config = ConfigDict(extra="forbid")

    formato: Literal["pdf"]
    fecha: date
    franja_id: int = Field(ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
