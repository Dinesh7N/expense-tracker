"""add_is_active_to_transactions

Revision ID: 74e82df412fd
Revises: d4c8665aa27b
Create Date: 2026-04-05 00:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "74e82df412fd"
down_revision = "d4c8665aa27b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )


def downgrade() -> None:
    op.drop_column("transactions", "is_active")
