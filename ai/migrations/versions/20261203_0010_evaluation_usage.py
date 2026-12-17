"""Token usage for reproducible provider comparisons.

Revision ID: 20261203_0010
Revises: 20261203_0009
"""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0010"
down_revision = "20261203_0009"


def upgrade() -> None:
    op.add_column("evaluation_result", sa.Column("prompt_tokens", sa.Integer(), nullable=True))
    op.add_column("evaluation_result", sa.Column("completion_tokens", sa.Integer(), nullable=True))
    op.add_column("evaluation_result", sa.Column("embedding_tokens", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("evaluation_result", "embedding_tokens")
    op.drop_column("evaluation_result", "completion_tokens")
    op.drop_column("evaluation_result", "prompt_tokens")
