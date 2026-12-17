"""Track per-case evaluation retry attempts.

Revision ID: 20261202_0008
Revises: 20261202_0007
"""

import sqlalchemy as sa
from alembic import op

revision = "20261202_0008"
down_revision = "20261202_0007"


def upgrade():
    op.add_column(
        "evaluation_result", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
    )


def downgrade():
    op.drop_column("evaluation_result", "attempts")
