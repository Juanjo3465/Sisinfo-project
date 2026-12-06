"""cargas_indice_cargada_en_id: índice compuesto para listado general ordenado por `cargada_en DESC, id DESC`

Revision ID: d4e7b3c5f921
Revises: c3d6a2b4e810
Create Date: 2026-12-06 15:28:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d4e7b3c5f921"
down_revision: str | None = "c3d6a2b4e810"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_carga_cargada_en_id", "carga", ["cargada_en", "id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_carga_cargada_en_id", table_name="carga")
