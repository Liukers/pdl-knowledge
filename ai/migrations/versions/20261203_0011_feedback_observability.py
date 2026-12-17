"""Feedback, evaluation datasets, and request-linked observability.

Revision ID: 20261203_0011
Revises: 20261203_0010
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261203_0011"
down_revision = "20261203_0010"


def upgrade() -> None:
    op.create_table(
        "message_feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("message.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("value", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("message_id", "user_id", name="uq_message_feedback_user"),
    )
    op.add_column("message", sa.Column("request_id", sa.String(length=36), nullable=True))
    op.add_column("message", sa.Column("candidate_count", sa.Integer(), nullable=True))
    op.add_column("message", sa.Column("context_chunk_count", sa.Integer(), nullable=True))
    op.create_index("ix_message_request_id", "message", ["request_id"])
    op.add_column("ingest_job", sa.Column("request_id", sa.String(length=36), nullable=True))
    op.add_column("cleanup_task", sa.Column("request_id", sa.String(length=36), nullable=True))
    op.create_table(
        "evaluation_dataset",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kb_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.String(length=128), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("cases", postgresql.JSONB(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("kb_id", "version", name="uq_evaluation_dataset_version"),
    )
    op.add_column(
        "evaluation_run",
        sa.Column("dataset_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "evaluation_run", sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.add_column("evaluation_run", sa.Column("created_by", sa.BigInteger(), nullable=True))
    op.add_column("evaluation_run", sa.Column("request_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        "fk_evaluation_run_dataset",
        "evaluation_run",
        "evaluation_dataset",
        ["dataset_id"],
        ["id"],
    )
    op.create_index("ix_evaluation_run_request_id", "evaluation_run", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_evaluation_run_request_id", table_name="evaluation_run")
    op.drop_constraint("fk_evaluation_run_dataset", "evaluation_run", type_="foreignkey")
    op.drop_column("evaluation_run", "request_id")
    op.drop_column("evaluation_run", "created_by")
    op.drop_column("evaluation_run", "document_id")
    op.drop_column("evaluation_run", "dataset_id")
    op.drop_table("evaluation_dataset")
    op.drop_column("cleanup_task", "request_id")
    op.drop_column("ingest_job", "request_id")
    op.drop_index("ix_message_request_id", table_name="message")
    op.drop_column("message", "context_chunk_count")
    op.drop_column("message", "candidate_count")
    op.drop_column("message", "request_id")
    op.drop_table("message_feedback")
