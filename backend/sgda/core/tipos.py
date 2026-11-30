"""Tipos y ayudas reutilizables para los modelos [MD 1], [guía B1 T7].

Las FK se declaran con texto (`ForeignKey("tabla.id")`), sin importar clases ni
`relationship()` entre módulos, para no romper los contratos de import-linter. El
tipo de la columna FK coincide en tipo y signo con la clave que referencia:
`IdGrande` (BIGINT UNSIGNED) para tablas de alto volumen, `IdNormal` (INT UNSIGNED)
para las demás.

Los instantes son `DATETIME(6)` en UTC (`InstanteUTC`); al leerlos llegan sin zona
y se tratan como UTC (ver `core.tiempo.a_local`). El dinero es `DECIMAL`, nunca
`FLOAT`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.dialects.mysql import BIGINT, DATETIME, INTEGER
from sqlalchemy.orm import MappedColumn, mapped_column

# Identificadores: el tipo y el signo que comparten una PK y las FK que la apuntan.
IdGrande = BIGINT(unsigned=True)
IdNormal = INTEGER(unsigned=True)

# Instante UTC con microsegundos.
InstanteUTC = DATETIME(fsp=6)


def dinero_unitario() -> Numeric:
    """Precio unitario: DECIMAL(14,5) [MD 1]."""
    return Numeric(14, 5, asdecimal=True)


def dinero_total() -> Numeric:
    """Valor por línea o total: DECIMAL(16,5) [MD 1]."""
    return Numeric(16, 5, asdecimal=True)


def fk(objetivo: str, *, grande: bool = False, use_alter: bool = False, **kw: Any) -> MappedColumn:
    """Columna de clave foránea por texto, con el tipo correcto y RESTRICT.

    `objetivo` es "tabla.id"; `grande=True` cuando la tabla referida es de alto
    volumen (PK BIGINT UNSIGNED). `ON DELETE RESTRICT` por convención [MD 1].
    `use_alter=True` difiere la FK a un ALTER posterior: necesario para romper un
    ciclo entre dos tablas (p. ej. novedad <-> ajuste) y que la migración ordene.
    """
    tipo = IdGrande if grande else IdNormal
    return mapped_column(tipo, ForeignKey(objetivo, ondelete="RESTRICT", use_alter=use_alter), **kw)
