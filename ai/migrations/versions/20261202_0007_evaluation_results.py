"""Persistent per-case evaluation results and run leases.

Revision ID: 20261202_0007
Revises: 20261202_0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261202_0007"
down_revision = "20261202_0006"


def upgrade() -> None:
    op.add_column("evaluation_run", sa.Column("lease_owner", sa.String(length=255), nullable=True))
    op.add_column(
        "evaluation_run", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "evaluation_result",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("evaluation_run.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "top_chunk_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("hit", sa.Boolean()),
        sa.Column("outcome", sa.String(length=32)),
        sa.Column("citation_correct", sa.Boolean()),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("first_token_latency_ms", sa.Integer()),
        sa.Column("error", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("run_id", "case_id", name="uq_evaluation_result_run_case"),
    )


def downgrade() -> None:
    op.drop_table("evaluation_result")
    op.drop_column("evaluation_run", "lease_expires_at")
    op.drop_column("evaluation_run", "lease_owner")
