"""Filtros y respuestas de las consultas de `cargas` [API 1.5], [API 5], [LT 9.4].

Los filtros heredan `extra="forbid"`: un parámetro que no está aquí da 400
`filtro_no_permitido`. Se reciben con `Annotated[Filtros, Query()]`."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sgda.core.paginacion import FiltrosBase, RangoFechas

TipoCarga = Literal[
    "dinamica_hospitalizacion",
    "dinamica_urgencias",
    "censo_hospitalizacion",
    "censo_urgencias",
    "convenios",
    "biometrico",
    "contingencia",
]
EstadoCarga = Literal[
    "validando", "rechazada", "por_corregir", "lista", "aplicando", "incluida", "publicada",
    "descartada",
]  # fmt: skip
TipoObservacion = Literal[
    "error", "inconsistencia", "diferencia_censo", "dieta_no_reconocida", "aviso_nada_via_oral",
    "fuera_del_periodo", "seccion_ya_enviada", "ya_registrado",
]  # fmt: skip
EstadoObservacion = Literal["por_corregir", "corregida", "aceptada"]


class FiltrosCargas(FiltrosBase):
    """`GET /cargas`. `desde` y `hasta` son fechas **de carga** (hora local); sin ellas,
    los últimos 15 días, con tope de 93 [API 1.5]. Si se filtra por `fecha_servicio` o
    `periodo_id` y no se da rango, no se limita por fecha de carga: una carga tardía de
    una fecha vieja debe aparecer."""

    tipo: TipoCarga | None = None
    tipos: str | None = None
    estado: EstadoCarga | None = None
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
        validos = set(get_args(TipoCarga))
        invalidos = [p for p in partes if p not in validos]
        if invalidos:
            raise ValueError(f"Tipo de carga no válido: {invalidos[0]}")
        return ",".join(partes)

    @property
    def lista_tipos(self) -> tuple[str, ...] | None:
        if not self.tipos:
            return None
        return tuple(p for p in self.tipos.split(",") if p)

    @model_validator(mode="after")
    def _rango(self) -> FiltrosCargas:
        fijado = self.fecha_servicio is not None or self.periodo_id is not None
        if self.desde is None and self.hasta is None and fijado:
            return self
        rango = RangoFechas(desde=self.desde, hasta=self.hasta)  # defecto, orden y tope
        self.desde, self.hasta = rango.desde, rango.hasta
        return self


class FiltrosObservaciones(BaseModel):
    """`GET /cargas/{id}/observaciones`: solo `tipo`, `estado`, `pagina` y `tamano`."""

    model_config = ConfigDict(extra="forbid")

    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=50, ge=1, le=200)
    tipo: TipoObservacion | None = None
    estado: EstadoObservacion | None = None

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


# --- Respuestas -------------------------------------------------------------------


class Ref(BaseModel):
    id: int
    nombre: str | None = None


class ArchivoRef(BaseModel):
    id: int
    nombre: str
    filas: int | None = None


class PeriodoRef(BaseModel):
    id: int
    nombre: str | None = None
    estado: str | None = None


class SeccionRef(BaseModel):
    id: int
    codigo: str | None = None
    nombre: str | None = None


class CargaItem(BaseModel):
    id: int
    tipo: str
    subtipo: str | None
    estado: str
    fecha_servicio: date | None
    franja: Ref | None
    archivo: ArchivoRef | None
    cargada_por: Ref
    cargada_en: str
    tardia: bool
    periodo: PeriodoRef | None
    filas_leidas: int
    filas_validas: int
    filas_con_error: int
    filas_novedad: int
    mensaje_rechazo: str | None


class CargaDetalle(CargaItem):
    motivo: str | None
    generado_en: str | None
    secciones: list[SeccionRef]
    resumen: dict[str, Any]


class RevisionObservacion(BaseModel):
    """Cuerpo de `PATCH /cargas/{id}/observaciones/{observacion_id}`: `corregir` con un
    valor o `aceptar` con una nota."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    accion: Literal["corregir", "aceptar"]
    correccion: str | None = Field(default=None, max_length=255)
    nota: str | None = Field(default=None, max_length=255)
    guardar_equivalencia: bool = False


class FilaRef(BaseModel):
    id: int
    numero_fila: int


class ObservacionItem(BaseModel):
    id: int
    fila: FilaRef
    tipo: str
    campo: str
    valor_archivo: str | None
    que_corregir: str
    sugerencia: str | None
    guardar_equivalencia: bool
    correccion: str | None
    nota: str | None
    estado: str
    bloquea: bool
    corregida_por: Ref | None
    corregida_en: str | None


class EstadoActualCarga(BaseModel):
    """Estado y contadores de la carga tras una revisión."""

    id: int
    estado: str
    observaciones_abiertas: int
    filas_leidas: int
    filas_validas: int
    filas_con_error: int
    filas_novedad: int


class ResultadoObservacion(BaseModel):
    observacion: ObservacionItem
    carga: EstadoActualCarga


class ResultadoSugerencias(BaseModel):
    aceptadas: int
    carga: EstadoActualCarga


class ResultadoDescarte(BaseModel):
    id: int
    estado: str
    descartada_por: Ref
    descartada_en: str
