"""reportes_indice_periodo_tipo: índice no único (periodo_id, tipo) en `reporte` (D8, P11).

Sirve a la búsqueda de fotos de un periodo y al bloqueo `FOR UPDATE` con el que se
guardan, para que quede una sola `vigente = True` por `(periodo_id, tipo)`.

Revision ID: d8e1a3c5b7f9
Revises: a7b1c2d3e4f5
Create Date: 2026-12-08 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d8e1a3c5b7f9"
down_revision: str | None = "a7b1c2d3e4f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_INDICE_FK = "fk_reporte_periodo_id_periodo"


def upgrade() -> None:
    op.create_index("ix_reporte_periodo_tipo", "reporte", ["periodo_id", "tipo"], unique=False)
    # El compuesto ya cubre la FK. Si quedó un índice propio de la FK (lo repone el
    # downgrade), se quita para que el esquema sea igual por cualquier camino.
    indices = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("reporte")}
    if _INDICE_FK in indices:
        op.drop_index(_INDICE_FK, table_name="reporte")


def downgrade() -> None:
    # MySQL descarta el índice implícito de la FK `periodo_id` al crear el compuesto
    # (este ya la cubre). Se repone antes de borrar el compuesto: sin él, MySQL no deja
    # quitarlo («needed in a foreign key constraint»).
    op.create_index(_INDICE_FK, "reporte", ["periodo_id"], unique=False)
    op.drop_index("ix_reporte_periodo_tipo", table_name="reporte")
