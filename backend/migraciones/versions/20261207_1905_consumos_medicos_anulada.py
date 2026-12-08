"""consumos_medicos_anulada: columna lógica anulada en comida_medico (sin DELETE, LT 9.1).

Revision ID: a7b1c2d3e4f5
Revises: f6a9d5e7b143
Create Date: 2026-12-07 19:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7b1c2d3e4f5"
down_revision: str | None = "f6a9d5e7b143"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "comida_medico",
        sa.Column(
            "anulada",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("comida_medico", "anulada")
