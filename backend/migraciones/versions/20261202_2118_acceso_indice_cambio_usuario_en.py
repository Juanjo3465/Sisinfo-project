"""acceso_indice_cambio_usuario_en

Revision ID: b2d5f0a3c912
Revises: a1c4e9f2b801
Create Date: 2026-12-02 21:18:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b2d5f0a3c912"
down_revision: str | None = "a1c4e9f2b801"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("en", "cambio_usuario", ["en"], unique=False)


def downgrade() -> None:
    op.drop_index("en", table_name="cambio_usuario")
