"""Record chat token usage and first-token latency.

Revision ID: 20261202_0006
Revises: 20261202_0005
"""

import sqlalchemy as sa
from alembic import op

revision = "20261202_0006"
down_revision = "20261202_0005"


def upgrade() -> None:
    op.add_column("message", sa.Column("prompt_tokens", sa.Integer(), nullable=True))
    op.add_column("message", sa.Column("completion_tokens", sa.Integer(), nullable=True))
    op.add_column("message", sa.Column("first_token_latency_ms", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("message", "first_token_latency_ms")
    op.drop_column("message", "completion_tokens")
    op.drop_column("message", "prompt_tokens")
