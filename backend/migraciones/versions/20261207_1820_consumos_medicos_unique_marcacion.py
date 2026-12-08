"""consumos_medicos_unique_marcacion: UNIQUE 1-a-1 en comida_medico.marcacion_id (S-41/CL-12).

Revision ID: f6a9d5e7b143
Revises: e5f8c4d6a032
Create Date: 2026-12-07 18:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "f6a9d5e7b143"
down_revision: str | None = "e5f8c4d6a032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_comida_medico_marcacion",
        "comida_medico",
        ["marcacion_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_comida_medico_marcacion",
        "comida_medico",
        type_="unique",
    )
