"""cargas_campos: guarda en `carga` los campos del formulario que `aplicar` necesita

Revision ID: b2c4a1d9e7f0
Revises: 3880a882d3c7
Create Date: 2026-12-05 11:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "b2c4a1d9e7f0"
down_revision: str | None = "3880a882d3c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("carga", sa.Column("campos", mysql.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("carga", "campos")
