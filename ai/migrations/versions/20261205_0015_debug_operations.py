"""Record diagnostic provider usage separately from product conversations.

Revision ID: 20261205_0015
Revises: 20261204_0014
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261205_0015"
down_revision = "20261204_0014"


def upgrade() -> None:
    op.add_column(
        "message",
        sa.Column(
            "context_chunk_ids",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.create_table(
        "debug_operation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("kb_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column("embedding_tokens", sa.BigInteger(), nullable=True),
        sa.Column(
            "embedding_usage_complete", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("debug", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("request_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_debug_operation_kb_id", "debug_operation", ["kb_id"])
    op.create_index("ix_debug_operation_request_id", "debug_operation", ["request_id"])
    op.create_index("ix_debug_operation_created_at", "debug_operation", ["created_at"])


def downgrade() -> None:
    op.drop_table("debug_operation")
    op.drop_column("message", "context_chunk_ids")
