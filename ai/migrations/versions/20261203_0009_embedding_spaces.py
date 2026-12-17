"""Isolated embedding spaces and generation-specific HNSW indexes.

Revision ID: 20261203_0009
Revises: 20261202_0008
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261203_0009"
down_revision = "20261202_0008"
DEFAULT_SPACE_ID = "00000000-0000-4000-8000-000000000001"


def upgrade() -> None:
    op.create_table(
        "embedding_space",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False, unique=True),
        sa.Column("generation", sa.Integer(), nullable=False, unique=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("similarity_threshold", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="building"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        sa.text(
            "INSERT INTO embedding_space "
            "(id, name, generation, provider, model, dimensions, similarity_threshold, "
            "status, activated_at) "
            "VALUES (CAST(:id AS uuid), 'aliyun-text-embedding-v4-1024', 1, 'aliyun', "
            "'text-embedding-v4', 1024, 0.6266976640975941, 'active', now())"
        ).bindparams(id=DEFAULT_SPACE_ID)
    )
    op.add_column(
        "document_version",
        sa.Column("embedding_space_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "document_chunk",
        sa.Column("embedding_space_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "document_chunk",
        sa.Column("embedding_generation", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(
        sa.text("UPDATE document_version SET embedding_space_id = CAST(:id AS uuid)").bindparams(
            id=DEFAULT_SPACE_ID
        )
    )
    op.execute(
        sa.text("UPDATE document_chunk SET embedding_space_id = CAST(:id AS uuid)").bindparams(
            id=DEFAULT_SPACE_ID
        )
    )
    op.alter_column("document_version", "embedding_space_id", nullable=False)
    op.alter_column("document_chunk", "embedding_space_id", nullable=False)
    op.create_foreign_key(
        "fk_document_version_embedding_space",
        "document_version",
        "embedding_space",
        ["embedding_space_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_document_chunk_embedding_space",
        "document_chunk",
        "embedding_space",
        ["embedding_space_id"],
        ["id"],
    )
    op.create_index(
        "ix_document_chunk_space_generation",
        "document_chunk",
        ["embedding_space_id", "embedding_generation"],
    )
    op.drop_index("ix_document_chunk_embedding_hnsw", table_name="document_chunk")
    for generation in (1, 2):
        op.create_index(
            f"ix_document_chunk_embedding_gen{generation}_hnsw",
            "document_chunk",
            ["embedding"],
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=sa.text(f"embedding_generation = {generation}"),
        )


def downgrade() -> None:
    for generation in (1, 2):
        op.drop_index(
            f"ix_document_chunk_embedding_gen{generation}_hnsw", table_name="document_chunk"
        )
    op.create_index(
        "ix_document_chunk_embedding_hnsw",
        "document_chunk",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.drop_index("ix_document_chunk_space_generation", table_name="document_chunk")
    op.drop_constraint("fk_document_chunk_embedding_space", "document_chunk", type_="foreignkey")
    op.drop_constraint(
        "fk_document_version_embedding_space", "document_version", type_="foreignkey"
    )
    op.drop_column("document_chunk", "embedding_generation")
    op.drop_column("document_chunk", "embedding_space_id")
    op.drop_column("document_version", "embedding_space_id")
    op.drop_table("embedding_space")
