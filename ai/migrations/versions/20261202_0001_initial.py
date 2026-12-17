"""Initial AI domain schema.

Revision ID: 20261202_0001
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "20261202_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def uuid_type() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "document",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column("kb_id", uuid_type(), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False, unique=True),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="uploaded"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("current_version", sa.Integer(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        *timestamps(),
    )
    op.create_index("ix_document_kb_id", "document", ["kb_id"])

    op.create_table(
        "document_version",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column(
            "document_id",
            uuid_type(),
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("parser", sa.String(length=64), nullable=False),
        sa.Column("embedding_model", sa.String(length=255), nullable=False),
        sa.Column("chunker_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="uploaded"),
        *timestamps(),
        sa.UniqueConstraint("document_id", "version", name="uq_document_version_document_version"),
    )

    op.create_table(
        "document_chunk",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column(
            "document_version_id",
            uuid_type(),
            sa.ForeignKey("document_version.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kb_id", uuid_type(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "heading_path",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "document_version_id",
            "content_hash",
            "chunk_index",
            name="uq_document_chunk_idempotency",
        ),
    )
    op.create_index(
        "ix_document_chunk_kb_version",
        "document_chunk",
        ["kb_id", "document_version_id"],
    )
    op.create_index(
        "ix_document_chunk_embedding_hnsw",
        "document_chunk",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "ingest_job",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column(
            "document_version_id",
            uuid_type(),
            sa.ForeignKey("document_version.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("lease_owner", sa.String(length=255), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        *timestamps(),
    )
    op.create_index("ix_ingest_job_status_lease", "ingest_job", ["status", "lease_expires_at"])

    op.create_table(
        "conversation",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False, server_default=""),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_conversation_user_id", "conversation", ["user_id"])

    op.create_table(
        "message",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column(
            "conversation_id",
            uuid_type(),
            sa.ForeignKey("conversation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("original_question", sa.Text(), nullable=True),
        sa.Column("rewritten_question", sa.Text(), nullable=True),
        sa.Column(
            "authorized_kb_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("outcome", sa.String(length=32), nullable=True),
        sa.Column("model", sa.String(length=255), nullable=True),
        sa.Column("prompt_version", sa.String(length=64), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_message_conversation_created", "message", ["conversation_id", "created_at"])

    op.create_table(
        "citation",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column(
            "message_id",
            uuid_type(),
            sa.ForeignKey("message.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_id", uuid_type(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=False),
        sa.UniqueConstraint("message_id", "ordinal", name="uq_citation_message_ordinal"),
    )
    op.create_index("ix_citation_message_ordinal", "citation", ["message_id", "ordinal"])

    op.create_table(
        "evaluation_case",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column("kb_id", uuid_type(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answerable", sa.Boolean(), nullable=False),
        sa.Column(
            "expected_chunk_ids",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_evaluation_case_kb_enabled", "evaluation_case", ["kb_id", "enabled"])

    op.create_table(
        "evaluation_run",
        sa.Column("id", uuid_type(), primary_key=True),
        sa.Column("config_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column(
            "metrics", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")
        ),
        *timestamps(),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("evaluation_run")
    op.drop_table("evaluation_case")
    op.drop_table("citation")
    op.drop_table("message")
    op.drop_table("conversation")
    op.drop_table("ingest_job")
    op.drop_table("document_chunk")
    op.drop_table("document_version")
    op.drop_table("document")
