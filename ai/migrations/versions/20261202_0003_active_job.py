"""Enforce one active ingest job per document version.

Revision ID: 20261202_0003
Revises: 20261202_0002
"""

from alembic import op

revision = "20261202_0003"
down_revision = "20261202_0002"


def upgrade() -> None:
    op.execute(
        "CREATE UNIQUE INDEX uq_ingest_job_active_version ON ingest_job(document_version_id) "
        "WHERE status IN ('queued', 'running')"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_ingest_job_active_version")
