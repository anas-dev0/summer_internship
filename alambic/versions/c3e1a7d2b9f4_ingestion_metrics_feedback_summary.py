"""ingestion metrics, message feedback/trace id, conversation summary

Revision ID: c3e1a7d2b9f4
Revises: f738cfe2f15c
Create Date: 2026-11-10 12:00:00.000000

Idempotent: on a fresh database the tables are created by `create_all` at
startup (already including these columns), so every column is only added
when it does not exist yet.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3e1a7d2b9f4"
down_revision: Union[str, Sequence[str], None] = "f738cfe2f15c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


NEW_COLUMNS: dict[str, list[sa.Column]] = {
    "documents": [
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("parsed_by", sa.String(16), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=True),
        sa.Column("verification_corrected", sa.Boolean(), nullable=True),
        sa.Column("processing_seconds", sa.Float(), nullable=True),
    ],
    "messages": [
        sa.Column("trace_id", sa.String(64), nullable=True),
        sa.Column("feedback", sa.SmallInteger(), nullable=True),
    ],
    "conversations": [
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column(
            "summary_message_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    ],
}


def _existing_columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return set()
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    for table, columns in NEW_COLUMNS.items():
        existing = _existing_columns(table)
        for column in columns:
            if column.name not in existing:
                op.add_column(table, column)


def downgrade() -> None:
    for table, columns in NEW_COLUMNS.items():
        existing = _existing_columns(table)
        for column in columns:
            if column.name in existing:
                op.drop_column(table, column.name)
