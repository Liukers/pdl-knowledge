"""Persist parsed chunk source positions.

Revision ID: 20261202_0004
Revises: 20261202_0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261202_0004"
down_revision = "20261202_0003"


def upgrade() -> None:
    op.add_column(
        "document_chunk",
        sa.Column(
            "source_positions",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("document_chunk", "source_positions")
