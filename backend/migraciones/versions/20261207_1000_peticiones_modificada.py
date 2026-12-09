"""peticiones_modificada: `modificada_en` y `modificada_por` en `peticion_extra` (D7, guía P4)

Hito «modificada» del seguimiento de `GET /peticiones-extra/{id}` [API 8] y avisos de
peticiones modificadas para el contratista, sin consultar la bitácora en caliente.

Revision ID: 132f1cbdf436
Revises: a7b1c2d3e4f5
Create Date: 2026-12-07 10:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "132f1cbdf436"
down_revision: str | None = "a7b1c2d3e4f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "peticion_extra", sa.Column("modificada_en", mysql.DATETIME(fsp=6), nullable=True)
    )
    op.add_column(
        "peticion_extra",
        sa.Column("modificada_por", mysql.INTEGER(unsigned=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_peticion_extra_modificada_por_usuario"),
        "peticion_extra",
        "usuario",
        ["modificada_por"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_peticion_extra_modificada_por_usuario"), "peticion_extra", type_="foreignkey"
    )
    op.drop_column("peticion_extra", "modificada_por")
    op.drop_column("peticion_extra", "modificada_en")
