"""Filtros, rango de fechas y paginación de listas [API 1.5], [LT 9.4].

- `FiltrosBase`: lista blanca de filtros (`extra="forbid"`), con `pagina`, `tamano`
  y `q`. Un filtro no declarado produce 400 `filtro_no_permitido` (lo traduce el
  manejador de `core.errores`).
- `RangoFechas`: `desde`/`hasta` de fechas de servicio; por defecto los últimos 15
  días; tope de 93 días (366 en consultas agrupadas). Supera el tope -> 400
  `rango_invalido`.
- `Pagina[T]` y `paginar(...)`: respuesta `{elementos, total, pagina, tamano}` con
  orden estable.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from sgda.core.errores import RangoInvalido
from sgda.core.tiempo import ahora_utc, fecha_local

# Valores por defecto y topes [API 1.5].
DIAS_POR_DEFECTO = 15
TOPE_DIAS = 93
TOPE_DIAS_AGRUPADO = 366
TAMANO_POR_DEFECTO = 50
TAMANO_MAXIMO = 200


class FiltrosBase(BaseModel):
    """Base de los filtros de una lista: solo acepta los filtros declarados."""

    model_config = ConfigDict(extra="forbid")

    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=TAMANO_POR_DEFECTO, ge=1, le=TAMANO_MAXIMO)
    q: str | None = Field(default=None, max_length=60)

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


class RangoFechas(BaseModel):
    """Rango de fechas de servicio con tope. Subclasear con `tope_dias` = 366 para
    las consultas agrupadas (liquidación, reportes)."""

    model_config = ConfigDict(extra="forbid")

    tope_dias: ClassVar[int] = TOPE_DIAS

    desde: date | None = None
    hasta: date | None = None

    @model_validator(mode="after")
    def _resolver_y_validar(self) -> RangoFechas:
        hoy = fecha_local(ahora_utc())
        if self.hasta is None:
            self.hasta = hoy
        if self.desde is None:
            self.desde = self.hasta - timedelta(days=DIAS_POR_DEFECTO - 1)
        if self.desde > self.hasta:
            raise RangoInvalido(
                "La fecha 'desde' no puede ser posterior a 'hasta'.",
                {"desde": "Debe ser anterior o igual a 'hasta'."},
            )
        if (self.hasta - self.desde).days + 1 > self.tope_dias:
            raise RangoInvalido(
                f"El rango no puede superar {self.tope_dias} días.",
                {"hasta": f"Máximo {self.tope_dias} días desde 'desde'."},
            )
        return self


class RangoFechasAgrupado(RangoFechas):
    """Rango con tope de 366 días para liquidación y reportes [API 1.5]."""

    tope_dias: ClassVar[int] = TOPE_DIAS_AGRUPADO


class Pagina[T](BaseModel):
    """Respuesta estándar de una lista [API 1.5]."""

    elementos: list[T]
    total: int
    pagina: int
    tamano: int


def paginar[T](db: Session, consulta: Select, filtros: FiltrosBase) -> Pagina[T]:
    """Ejecuta una consulta YA ORDENADA con límite y desplazamiento, y arma la
    página. El orden estable (fecha e `id`) lo pone quien llama [LT 9.4 regla 7].
    """
    total = db.scalar(_consulta_total(consulta)) or 0
    filas = (
        db.execute(consulta.limit(filtros.tamano).offset(filtros.desplazamiento)).scalars().all()
    )
    return Pagina(
        elementos=list(filas),
        total=int(total),
        pagina=filtros.pagina,
        tamano=filtros.tamano,
    )


def _consulta_total(consulta: Select) -> Select:
    """Cuenta las filas de la consulta sin su orden (más eficiente)."""
    return select(func.count()).select_from(consulta.order_by(None).subquery())
