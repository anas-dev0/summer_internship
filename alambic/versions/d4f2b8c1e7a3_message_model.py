"""chat model used for each assistant message

Revision ID: d4f2b8c1e7a3
Revises: c3e1a7d2b9f4
Create Date: 2026-11-11 18:00:00.000000

Idempotent, like the previous revision: only adds the column when missing.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4f2b8c1e7a3"
down_revision: Union[str, Sequence[str], None] = "c3e1a7d2b9f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(table) and column in {c["name"] for c in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("messages", "model"):
        op.add_column("messages", sa.Column("model", sa.String(128), nullable=True))


def downgrade() -> None:
    if _has_column("messages", "model"):
        op.drop_column("messages", "model")
