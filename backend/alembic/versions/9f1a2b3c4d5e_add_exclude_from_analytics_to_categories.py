"""add_exclude_from_analytics_to_categories

Revision ID: 9f1a2b3c4d5e
Revises: 74e82df412fd
Create Date: 2026-07-15 00:00:00
"""

import sqlalchemy as sa

from alembic import op

revision = "9f1a2b3c4d5e"
down_revision = "74e82df412fd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "categories",
        sa.Column(
            "exclude_from_analytics",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("categories", "exclude_from_analytics")
