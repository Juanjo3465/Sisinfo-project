"""Entradas y salidas HTTP de peticiones extra [API 8].

La coherencia `entrega_tipo` ↔ `franja_id`/`hora_entrega` la valida el dominio
(`dominio.validar_datos_de_entrega`) para responder el 400 con el campo exacto.
"""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from sgda.core.paginacion import FiltrosBase, RangoFechas

EstadoPeticion = Literal["registrada", "enviada", "cancelada", "no_elaborada", "no_entregada"]
TipoEntrega = Literal["ahora", "franja", "hora"]


class PeticionNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paciente_id: int = Field(ge=1)
    menu_dieta_id: int = Field(ge=1)
    cantidad: int = Field(ge=1)  # el máximo depende del producto: lo revisa el dominio
    entrega_tipo: TipoEntrega
    franja_id: int | None = Field(default=None, ge=1)
    hora_entrega: AwareDatetime | None = None
    justificacion: str | None = Field(default=None, max_length=500)
    confirmar: bool = False


class Referencia(BaseModel):
    id: int
    nombre: str | None = None


class PacienteRef(BaseModel):
    id: int
    nombre: str | None = None
    historia_clinica: str | None = None


class CamaRef(BaseModel):
    id: int
    codigo: str | None = None


class SeccionRef(BaseModel):
    id: int
    codigo: str | None = None
    nombre: str | None = None


class ProductoRef(BaseModel):
    id: int
    nombre: str
    categoria: str


class FranjaRef(BaseModel):
    id: int
    nombre: str | None = None
    tipo: str | None = None


class PrioridadRef(BaseModel):
    orden: int
    criterio_id: int
    criterio: str | None = None


class PeticionSalida(BaseModel):
    """JSON de [API 8] (`POST` 201 y detalle). Instantes en ISO-8601 UTC con `Z`."""

    id: int
    estado: EstadoPeticion
    paciente: PacienteRef
    cama: CamaRef | None
    servicio: Referencia
    seccion: SeccionRef
    producto: ProductoRef
    es_dieta: bool
    cantidad: int
    fecha: str
    entrega_tipo: TipoEntrega
    hora_entrega: str
    franja: FranjaRef
    editable_hasta: str | None
    justificacion: str | None
    prioridad: PrioridadRef | None
    registrada_por: Referencia
    registrada_en: str
    vista_por_cocina_en: str | None
    novedad_creada: bool = False
    version: int


class PeticionEditar(BaseModel):
    """`PATCH /peticiones-extra/{id}`: cantidad y/o entrega nueva, con `version` [API 8]."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    cantidad: int | None = Field(default=None, ge=1)
    entrega_tipo: TipoEntrega | None = None
    franja_id: int | None = Field(default=None, ge=1)
    hora_entrega: AwareDatetime | None = None


class Hito(BaseModel):
    """Paso del seguimiento: `registrada`, `modificada`, `vista_por_cocina`, `enviada`,
    `cancelada`, `no_elaborada` o `no_entregada`. `en` vacío si el instante es de otro
    módulo (envío de P5)."""

    hito: str
    en: str | None
    por: Referencia | None = None
    detalle: str | None = None


class PeticionDetalle(PeticionSalida):
    motivo_cancelacion: str | None = None
    justificacion_marca: str | None = None
    seguimiento: list[Hito]
    # M-4/F-4: el servidor decide si se puede editar/cancelar (estado, es_dieta/S-44 y
    # ventana) para que la UI no lo calcule con el reloj del navegador. Una petición de
    # dieta sale con `puede_cancelar = False` (S-44), así «Cancelar» no se ofrece.
    puede_editar: bool = False
    puede_cancelar: bool = False
    # M-8: instante de referencia del servidor (ISO UTC). El formulario de edición lo usa para
    # ofrecer franjas (adicional: solo las que aún no empezaron) sin leer el reloj del navegador.
    ahora_servidor: str


class FiltrosPeticiones(FiltrosBase, RangoFechas):
    """Lista blanca de filtros de `GET /peticiones-extra` [API 8]; uno desconocido → 400."""

    model_config = ConfigDict(extra="forbid")

    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    estado: EstadoPeticion | None = None
    es_dieta: bool | None = None
    entrega_tipo: TipoEntrega | None = None
