"""Persist provider and embedding usage for operational reporting.

Revision ID: 20261204_0014
Revises: 20261204_0013
"""

import sqlalchemy as sa
from alembic import op

revision = "20261204_0014"
down_revision = "20261204_0013"


def upgrade() -> None:
    op.add_column("message", sa.Column("provider", sa.String(length=64), nullable=True))
    op.add_column("document_version", sa.Column("embedding_tokens", sa.BigInteger(), nullable=True))
    op.add_column(
        "document_version",
        sa.Column(
            "embedding_usage_complete",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("document_version", "embedding_usage_complete")
    op.drop_column("document_version", "embedding_tokens")
    op.drop_column("message", "provider")
