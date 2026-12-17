"""Store original source metadata on each document version.

Revision ID: 20261204_0013
Revises: 20261203_0012
"""

import sqlalchemy as sa
from alembic import op

revision = "20261204_0013"
down_revision = "20261203_0012"


def upgrade() -> None:
    op.add_column("document_version", sa.Column("object_key", sa.String(length=512), nullable=True))
    op.add_column("document_version", sa.Column("filename", sa.String(length=512), nullable=True))
    op.add_column("document_version", sa.Column("mime_type", sa.String(length=255), nullable=True))
    op.add_column(
        "document_version", sa.Column("content_hash", sa.String(length=64), nullable=True)
    )
    op.add_column("document_version", sa.Column("size_bytes", sa.BigInteger(), nullable=True))
    op.execute(
        """
        UPDATE document_version AS version
        SET object_key = document.object_key,
            filename = document.filename,
            mime_type = document.mime_type,
            content_hash = 'legacy-' || substr(md5(version.id::text), 1, 57)
        FROM document
        WHERE document.id = version.document_id
        """
    )
    op.alter_column("document_version", "object_key", nullable=False)
    op.alter_column("document_version", "filename", nullable=False)
    op.alter_column("document_version", "mime_type", nullable=False)
    op.alter_column("document_version", "content_hash", nullable=False)


def downgrade() -> None:
    op.drop_column("document_version", "size_bytes")
    op.drop_column("document_version", "content_hash")
    op.drop_column("document_version", "mime_type")
    op.drop_column("document_version", "filename")
    op.drop_column("document_version", "object_key")
