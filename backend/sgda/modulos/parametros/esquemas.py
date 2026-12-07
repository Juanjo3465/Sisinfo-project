"""Esquemas de entrada/salida de `parametros` (Pydantic) [API 6]."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sgda.core.paginacion import FiltrosBase

# Dinero de entrada/salida como str para no perder precisión en JSON (Pydantic lo
# convierte a Decimal); los totales y presupuestos van con 2 decimales [API 1.1].
Dinero = Decimal


# --- Contrato y vigencias [API 6], [MD 6 `contrato`, `vigencia_presupuestal`] ----


class VigenciaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anio: int = Field(ge=2000, le=2100)
    valor: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    motivo: str = Field(min_length=1, max_length=255)


class ContratoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: str = Field(min_length=1, max_length=40)
    contratista: str = Field(min_length=1, max_length=120)
    nombre: str = Field(min_length=1, max_length=120)
    vigente_desde: date
    vigente_hasta: date
    valor_total: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    vigencias: list[VigenciaEntrada] = Field(default_factory=list)
    # Si viene, copia catálogo, costos, franjas, horarios, reglas e impuestos (D1).
    copiar_de: int | None = None

    @field_validator("vigencias")
    @classmethod
    def _sin_anios_duplicados(cls, v: list[VigenciaEntrada]) -> list[VigenciaEntrada]:
        anios = [item.anio for item in v]
        if len(anios) != len(set(anios)):
            raise ValueError("No puede haber años duplicados en las vigencias presupuestales.")
        return v

    @model_validator(mode="after")
    def _rango_valido(self) -> ContratoNuevo:
        if self.vigente_hasta < self.vigente_desde:
            raise ValueError("La vigencia de fin no puede ser anterior a la de inicio.")
        return self


class VigenciaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anio: int = Field(ge=2000, le=2100)
    valor: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    motivo: str = Field(min_length=1, max_length=255)


class ContratoEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: str | None = Field(default=None, min_length=1, max_length=40)
    contratista: str | None = Field(default=None, min_length=1, max_length=120)
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    vigente_desde: date | None = None
    vigente_hasta: date | None = None
    valor_total: Decimal | None = Field(default=None, ge=0, max_digits=16, decimal_places=2)
    vigencias: list[VigenciaEditar] | None = None
    motivo: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)

    @field_validator("vigencias")
    @classmethod
    def _sin_anios_duplicados(cls, v: list[VigenciaEditar] | None) -> list[VigenciaEditar] | None:
        if v is not None:
            anios = [item.anio for item in v]
            if len(anios) != len(set(anios)):
                raise ValueError("No puede haber años duplicados en las vigencias presupuestales.")
        return v

    @model_validator(mode="after")
    def _rango_valido(self) -> ContratoEditar:
        if (
            self.vigente_desde is not None
            and self.vigente_hasta is not None
            and self.vigente_hasta < self.vigente_desde
        ):
            raise ValueError("La vigencia de fin no puede ser anterior a la de inicio.")
        return self


# --- Catálogo: dietas, menús y adicionales [API 6], [MD 6 `menu_dieta`, `costo`] -

Categoria = Literal["dieta", "menu_medico", "adicional"]


class FiltrosMenusDietas(FiltrosBase):
    """Filtros de `GET /menus-dietas` (lista blanca)."""

    categoria: Categoria | None = None
    franja_id: int | None = None
    vigente: bool | None = None


class FranjaCostoEntrada(BaseModel):
    """Una franja con su costo inicial, al crear una dieta o menú de médicos."""

    model_config = ConfigDict(extra="forbid")

    franja_id: int
    costo: Decimal = Field(ge=0, max_digits=14, decimal_places=5)


class MenuDietaNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categoria: Categoria
    nombre: str = Field(min_length=1, max_length=80)
    codigo: str | None = Field(default=None, max_length=20)
    descripcion: str | None = Field(default=None, max_length=255)
    # Adicionales: un solo costo y una cantidad máxima opcional.
    cantidad_maxima: int | None = Field(default=None, ge=1)
    sin_servicio: bool = False
    disponible_desde: date
    motivo: str = Field(min_length=1, max_length=255)
    # Dietas y menús de médicos: franjas con costo inicial cada una.
    franjas: list[FranjaCostoEntrada] = Field(default_factory=list)
    # Adicionales: un único costo sin franja.
    costo: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=5)

    @field_validator("franjas")
    @classmethod
    def _sin_franjas_duplicadas(cls, v: list[FranjaCostoEntrada]) -> list[FranjaCostoEntrada]:
        ids = [fc.franja_id for fc in v]
        if len(ids) != len(set(ids)):
            raise ValueError("No puede haber franjas duplicadas en el catálogo.")
        return v

    @model_validator(mode="after")
    def _coherencia(self) -> MenuDietaNuevo:
        if self.sin_servicio:
            if self.categoria != "dieta":
                raise ValueError("La opción sin servicio (Nada vía oral) solo aplica a dietas.")
            return self  # Nada vía oral: sin costo ni franjas
        if self.categoria == "adicional":
            if self.costo is None:
                raise ValueError("Un adicional necesita un costo único.")
            if self.franjas:
                raise ValueError("Un adicional no lleva franjas; usa un costo único.")
        else:
            if not self.franjas:
                raise ValueError("Una dieta o menú necesita al menos una franja con costo.")
            if self.cantidad_maxima is not None:
                raise ValueError("La cantidad máxima solo aplica a adicionales.")
        return self


class MenuDietaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=1, max_length=80)
    codigo: str | None = Field(default=None, max_length=20)
    descripcion: str | None = Field(default=None, max_length=255)
    cantidad_maxima: int | None = Field(default=None, ge=1)
    # Reemplaza el conjunto de franjas del ítem (dietas y menús de médicos).
    franjas: list[int] | None = None
    # "Eliminar" en la pantalla: deja de ofrecerse desde esta fecha (nunca DELETE).
    disponible_hasta: date | None = None
    motivo: str = Field(min_length=1, max_length=255)
    version: int = Field(ge=1)

    @field_validator("franjas")
    @classmethod
    def _sin_franjas_duplicadas(cls, v: list[int] | None) -> list[int] | None:
        if v is not None and len(v) != len(set(v)):
            raise ValueError("No puede haber franjas duplicadas.")
        return v


class CostoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Vacío en adicionales (un solo costo sin franja).
    franja_id: int | None = None
    valor: Decimal = Field(ge=0, max_digits=14, decimal_places=5)
    vigente_desde: date
    motivo: str = Field(min_length=1, max_length=255)


# --- Incrementos de precio e impuestos [API 6], [MD 6] --------------------------


class IncrementoPrevisualizar(BaseModel):
    """Cuerpo de `POST /incrementos-precio/previsualizar` (consulta, no persiste)."""

    model_config = ConfigDict(extra="forbid")

    porcentaje: Decimal = Field(gt=Decimal("-100"), max_digits=7, decimal_places=4)
    categoria: Categoria | None = None  # None = todo el catálogo
    desde: date


class IncrementoAplicar(IncrementoPrevisualizar):
    """Cuerpo de `POST /incrementos-precio` (aplica y persiste)."""

    motivo: str = Field(min_length=1, max_length=255)


# --- Franjas, horarios y reglas [API 6], [MD 6 `franja`, `horario_franja`] -------

AplicaA = Literal["pacientes", "medicos", "ambos"]


class FiltroFranjas(BaseModel):
    """Filtro de `GET /franjas` (`fecha` e `incluir_inactivas` para hotelería)."""

    model_config = ConfigDict(extra="forbid")

    fecha: date | None = None
    incluir_inactivas: bool = False


class FranjaNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1, max_length=40)
    aplica_a: AplicaA
    # Horario inicial.
    desde: time
    hasta: time
    vigente_desde: date
    motivo: str = Field(min_length=1, max_length=255)

    @model_validator(mode="after")
    def _horario_valido(self) -> FranjaNueva:
        if self.desde >= self.hasta:
            raise ValueError("La hora de fin debe ser posterior a la de inicio.")
        return self


class FranjaEditar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=1, max_length=40)
    aplica_a: AplicaA | None = None
    orden: int | None = Field(default=None, ge=1)
    activa: bool | None = None
    version: int = Field(ge=1)
    motivo: str = Field(min_length=1, max_length=255)


class HorarioNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    desde: time
    hasta: time
    vigente_desde: date
    motivo: str = Field(min_length=1, max_length=255)

    @model_validator(mode="after")
    def _horario_valido(self) -> HorarioNuevo:
        if self.desde >= self.hasta:
            raise ValueError("La hora de fin debe ser posterior a la de inicio.")
        return self


class ReglaNueva(BaseModel):
    """Corte y ventana de dietas de una franja de pacientes (líder de Nutrición)."""

    model_config = ConfigDict(extra="forbid")

    antelacion_corte_min: int = Field(ge=0, le=1440)
    ventana_dietas_min: int = Field(ge=0, le=1440)
    vigente_desde: date
    motivo: str = Field(min_length=1, max_length=255)


ConceptoImpuesto = Literal["dieta", "adicional", "menu_medico"]


class ImpuestoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concepto: ConceptoImpuesto
    nombre: str = Field(min_length=1, max_length=80)
    porcentaje: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)
    vigente_desde: date
    motivo: str = Field(min_length=1, max_length=255)


# --- Periodos [API 6], [MD 6 `periodo`] -----------------------------------------

TipoPeriodo = Literal["mensual", "quincenal", "especial"]
EstadoPeriodo = Literal["abierto", "cerrando", "en_revision", "aprobado"]


class FiltrosPeriodos(FiltrosBase):
    """Filtros de `GET /periodos`: solo los declarados (lista blanca)."""

    estado: EstadoPeriodo | None = None
    desde: date | None = None
    hasta: date | None = None

    @model_validator(mode="after")
    def _rango_valido(self) -> FiltrosPeriodos:
        if self.desde is not None and self.hasta is not None and self.desde > self.hasta:
            raise ValueError("La fecha 'desde' no puede ser posterior a 'hasta'.")
        return self


class PeriodoNuevo(BaseModel):
    """Cuerpo de `POST /periodos` (abrir un periodo)."""

    model_config = ConfigDict(extra="forbid")

    # `tipo` por defecto lo resuelve el servicio con la configuración si no llega.
    tipo: TipoPeriodo | None = None
    desde: date
    hasta: date
    observacion: str | None = Field(default=None, max_length=255)
    nombre: str | None = Field(default=None, max_length=40)

    @field_validator("nombre", mode="before")
    @classmethod
    def _limpiar_nombre(cls, v: object) -> object:
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @model_validator(mode="after")
    def _rango_valido(self) -> PeriodoNuevo:
        if self.hasta < self.desde:
            raise ValueError("La fecha de fin no puede ser anterior a la de inicio.")
        return self


class PeriodoSalida(BaseModel):
    """Periodo para `hoteleria` (todos los campos de gestión)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    contrato_id: int
    nombre: str
    tipo: str
    desde: date
    hasta: date
    observacion: str | None
    estado: str
    cierre_forma: str | None = None
    cerrado_en: datetime | None = None
    cerrado_por: int | None = None
    aprobado_en: datetime | None = None
    aprobado_por: int | None = None
    version: int


class PeriodoSalidaReducida(BaseModel):
    """Periodo para `nutricion` y `docencia`: solo nombre, fechas y estado [API 6]."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    tipo: str
    desde: date
    hasta: date
    estado: str
