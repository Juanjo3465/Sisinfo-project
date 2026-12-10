"""Puertos de `reportes` hacia P2, P3, P4, P5, P7, P9 y P10 [LT 5.3], [guía P11 §1.3].

`reportes` lee datos de casi todos los módulos para Desempeño, Consumo, Presupuesto y
el PDF de Por despachar. Unos no están en `main` (P4, P5, P9, P10) y a otros les
falta la lectura que P11 necesita (P2, P3, P7, P9). Mientras tanto, P11 habla con
ellos por estos protocolos pequeños: en producción se registrará un adaptador
sobre el servicio real cuando la lectura exista, y en pruebas se inyecta un doble
(`pruebas/modulos/reportes/dobles.py`).

Reglas de todas las lecturas:

- Sin comprobar permisos: el endpoint de `reportes` ya los comprobó.
- En lote y por rango (`desde`..`hasta`, ambos incluidos). Sin consultas por fila.
- Datos mínimos y **sin datos personales** (nada de nombres ni historias clínicas;
  la cama es el único dato de ubicación). Montos siempre en `Decimal`.
- Instantes en UTC sin zona, como los guarda la base.
- Las filas traen el **nombre** del servicio, la franja y el producto junto a su id,
  para que los reportes y sus archivos no muestren ids.
- Excepción: las páginas para exportar las listas de [API 16] (`pagina_*`) sí
  comprueban permiso y alcance, igual que el `GET` del dueño que reflejan.

`puerto_*()` devuelve `None` si nadie lo registró; el servicio decide qué mostrar.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol, runtime_checkable

from sqlalchemy.orm import Session

from sgda.core.seguridad import UsuarioActual

# --- Filas que devuelven los puertos ----------------------------------------------


@dataclass(frozen=True)
class PeticionReporte:
    """Una petición extra (P4) para oportunidad y conteos."""

    id: int
    fecha: date
    franja_id: int
    servicio_id: int
    menu_dieta_id: int
    cantidad: int
    entrega_tipo: str  # 'ahora' | 'franja' | 'hora'
    registrada_en: datetime
    hora_entrega: datetime | None
    estado: str
    envio_id: int | None
    servicio_nombre: str | None = None
    producto_nombre: str | None = None


@dataclass(frozen=True)
class EnvioReporte:
    """Un envío (P5): cumplimiento y tardanza por servicio y franja."""

    id: int
    fecha: date
    franja_id: int
    servicio_id: int
    limite_en: datetime | None
    confirmado_en: datetime | None
    servicio_nombre: str | None = None
    franja_nombre: str | None = None


@dataclass(frozen=True)
class ConteoEntrega:
    """Marcas de entrega fallidas (P5) agrupadas."""

    fecha: date
    franja_id: int
    servicio_id: int
    estado: str  # 'no_elaborada' | 'no_entregada'
    cantidad: int


@dataclass(frozen=True)
class FilaDespacho:
    """Una fila del PDF «Descargar lista» de Por despachar (CL-08). Sin nombre ni
    historia clínica. `dieta`, `observaciones` y `restricciones` son texto clínico:
    `reportes` los omite si quien descarga es Hotelería."""

    servicio: str
    seccion: str
    prioridad_orden: int
    cama: str
    dieta: str
    observaciones: str | None
    restricciones: str | None


@dataclass(frozen=True)
class ConteoEspecialidad:
    especialidad: str
    cantidad: int


@dataclass(frozen=True)
class ValorServido:
    """Lo servido y liquidado (P10), agregado por día, franja, servicio, área y
    concepto. Base de Consumo."""

    fecha: date
    franja_id: int | None  # los adicionales no tienen franja
    servicio_id: int | None
    area: str  # 'hospitalizacion' | 'urgencias' | …
    concepto: str  # 'dieta' | 'adicional' | 'residente' | 'interno' | …
    cantidad: int
    subtotal: Decimal
    impuesto: Decimal
    total: Decimal
    servicio_nombre: str | None = None


@dataclass(frozen=True)
class LiquidacionPeriodo:
    """Total liquidado de un periodo (P10). `final` al aprobar; `provisional` mientras
    está abierto o en revisión. Un periodo puede tener las dos: cuenta la final."""

    periodo_id: int
    anio: int
    desde: date
    hasta: date
    tipo: str  # 'final' | 'provisional'
    total: Decimal


@dataclass(frozen=True)
class PeriodoReporte:
    """Un periodo de liquidación (P2), solo lo que el reporte necesita."""

    id: int
    desde: date
    hasta: date
    estado: str  # 'abierto' | 'cerrando' | 'en_revision' | 'aprobado'


@dataclass(frozen=True)
class VigenciaPresupuestal:
    anio: int
    valor: Decimal


@dataclass(frozen=True)
class ContratoPresupuesto:
    contrato_id: int
    valor_total: Decimal
    vigencias: tuple[VigenciaPresupuestal, ...]


@dataclass(frozen=True)
class ResumenComidasMedicos:
    """Comidas de médicos frente a convenios (P7) en el rango."""

    dentro_convenio: int
    fuera_convenio: int
    sin_marcacion: int


@dataclass(frozen=True)
class PaginaExportable:
    """Una página de una lista de [API 16] para exportarla: los mismos `elementos`
    (diccionarios) que devuelve el `GET` del dueño, y el `total` de la consulta."""

    elementos: list[dict]
    total: int


# --- Protocolos -------------------------------------------------------------------


@runtime_checkable
class PuertoParametros(Protocol):
    """P2. Lecturas que faltan: periodo por id y contrato vigente con vigencias, sin
    usuario."""

    def periodo(self, db: Session, periodo_id: int) -> PeriodoReporte | None: ...

    def contrato_vigente(self, db: Session, fecha: date) -> ContratoPresupuesto | None: ...


@runtime_checkable
class PuertoProgramacion(Protocol):
    """P3. Lecturas que faltan: camas ocupadas, dietas por especialidad y la lista de
    Por despachar."""

    def camas_ocupadas_por_dia(self, db: Session, desde: date, hasta: date) -> dict[date, int]:
        """Camas ocupadas según el censo, por día. Un día sin censo no aparece."""
        ...

    def dietas_por_especialidad(
        self, db: Session, desde: date, hasta: date
    ) -> list[ConteoEspecialidad]: ...

    def lista_por_despachar(
        self,
        db: Session,
        fecha: date,
        franja_id: int,
        servicio_id: int | None = None,
        seccion_id: int | None = None,
    ) -> list[FilaDespacho]:
        """Filas de la franja, en orden de servicio, sección y `prioridad_orden`."""
        ...


@runtime_checkable
class PuertoPeticiones(Protocol):
    """P4. Lectura que falta: peticiones del rango sin paginar ni filtrar por usuario."""

    def peticiones_para_reporte(
        self, db: Session, desde: date, hasta: date
    ) -> list[PeticionReporte]: ...

    def pagina_peticiones(
        self, db: Session, usuario: UsuarioActual, filtros: Any
    ) -> PaginaExportable:
        """Una página de `GET /peticiones-extra` con el **mismo permiso y alcance** que
        ese `GET` (403 si no). `filtros` trae los de la lista, con `pagina`/`tamano`."""
        ...


@runtime_checkable
class PuertoEnvios(Protocol):
    """P5 (no está en `main`)."""

    def envios_para_reporte(self, db: Session, desde: date, hasta: date) -> list[EnvioReporte]: ...

    def entregas_fallidas(self, db: Session, desde: date, hasta: date) -> list[ConteoEntrega]: ...

    def pagina_envios(self, db: Session, usuario: UsuarioActual, filtros: Any) -> PaginaExportable:
        """Una página de `GET /envios`, con su permiso y alcance."""
        ...


@runtime_checkable
class PuertoMedicos(Protocol):
    """P7. Lectura que falta: resumen por rango (hoy solo hay
    `comidas_del_periodo_para_cruce`, por periodo)."""

    def comidas_frente_a_convenios(
        self, db: Session, desde: date, hasta: date
    ) -> ResumenComidasMedicos: ...


@runtime_checkable
class PuertoCierre(Protocol):
    """P9 (rama sin fusionar). Lectura que falta: novedades por rango (hoy solo
    `resumen_novedades_periodo`, por periodo)."""

    def novedades_por_tipo(self, db: Session, desde: date, hasta: date) -> dict[str, int]: ...

    def contingencias_por_tipo(self, db: Session, desde: date, hasta: date) -> dict[str, int]:
        """Pendiente confirmar el dueño (P9 o las cargas de contingencia de P8)."""
        ...

    def pagina_novedades(
        self, db: Session, usuario: UsuarioActual, filtros: Any
    ) -> PaginaExportable:
        """Una página de `GET /novedades` (bandeja del rol del usuario)."""
        ...

    def ajustes_de_periodo(
        self, db: Session, usuario: UsuarioActual, periodo_id: int
    ) -> PaginaExportable:
        """Todos los ajustes de `GET /periodos/{id}/ajustes` (esa lista no pagina)."""
        ...


@runtime_checkable
class PuertoLiquidacion(Protocol):
    """P10 (no está en `main`)."""

    def valores_servidos(self, db: Session, desde: date, hasta: date) -> list[ValorServido]: ...

    def liquidaciones_de_periodos(
        self, db: Session, desde: date, hasta: date
    ) -> list[LiquidacionPeriodo]:
        """Finales y provisionales de los periodos que tocan el rango."""
        ...


# --- Registro ---------------------------------------------------------------------

_PROTOCOLOS: dict[str, type] = {
    "parametros": PuertoParametros,
    "programacion": PuertoProgramacion,
    "peticiones": PuertoPeticiones,
    "envios": PuertoEnvios,
    "medicos": PuertoMedicos,
    "cierre": PuertoCierre,
    "liquidacion": PuertoLiquidacion,
}

_registrados: dict[str, object] = {}


def registrar_puerto(nombre: str, implementacion: object) -> None:
    """Conecta un adaptador (o un doble en pruebas). Rechaza nombres desconocidos y
    objetos que no cumplen el protocolo."""
    protocolo = _PROTOCOLOS.get(nombre)
    if protocolo is None:
        raise ValueError(f"Puerto desconocido: {nombre!r}")
    if not isinstance(implementacion, protocolo):
        raise TypeError(f"{type(implementacion).__name__} no cumple {protocolo.__name__}")
    _registrados[nombre] = implementacion


def limpiar_puertos() -> None:
    """Desconecta todos los puertos (uso exclusivo en pruebas)."""
    _registrados.clear()


def puerto_parametros() -> PuertoParametros | None:
    return _registrados.get("parametros")  # type: ignore[return-value]


def puerto_programacion() -> PuertoProgramacion | None:
    return _registrados.get("programacion")  # type: ignore[return-value]


def puerto_peticiones() -> PuertoPeticiones | None:
    return _registrados.get("peticiones")  # type: ignore[return-value]


def puerto_envios() -> PuertoEnvios | None:
    return _registrados.get("envios")  # type: ignore[return-value]


def puerto_medicos() -> PuertoMedicos | None:
    return _registrados.get("medicos")  # type: ignore[return-value]


def puerto_cierre() -> PuertoCierre | None:
    return _registrados.get("cierre")  # type: ignore[return-value]


def puerto_liquidacion() -> PuertoLiquidacion | None:
    return _registrados.get("liquidacion")  # type: ignore[return-value]
