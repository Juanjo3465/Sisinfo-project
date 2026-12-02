"""acceso_indice_correo

Revision ID: a1c4e9f2b801
Revises: 3880a882d3c7
Create Date: 2026-12-02 10:58:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a1c4e9f2b801"
down_revision: str | None = "3880a882d3c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("correo", "usuario", ["correo"], unique=False)


def downgrade() -> None:
    op.drop_index("correo", table_name="usuario")
