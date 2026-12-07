"""archivos_indices: índices en `archivo` para depuración y verificación de referencias

Revision ID: c3d6a2b4e810
Revises: b2d5f0a3c912, b2c4a1d9e7f0
Create Date: 2026-12-06 14:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "c3d6a2b4e810"
down_revision: tuple[str, str] = ("b2d5f0a3c912", "b2c4a1d9e7f0")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_archivo_sha256", "archivo", ["sha256"], unique=False)
    op.create_index("ix_archivo_clase_expira", "archivo", ["clase", "expira_en"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_archivo_clase_expira", table_name="archivo")
    op.drop_index("ix_archivo_sha256", table_name="archivo")
