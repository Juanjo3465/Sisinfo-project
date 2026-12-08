"""convenios_festivo_activo: agrega columna `activo` a `festivo` para deshabilitar sin DELETE (D3)

Revision ID: e5f8c4d6a032
Revises: d4e7b3c5f921
Create Date: 2026-12-06 21:45:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5f8c4d6a032"
down_revision: str | None = "d4e7b3c5f921"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "festivo",
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    )


def downgrade() -> None:
    op.drop_column("festivo", "activo")
