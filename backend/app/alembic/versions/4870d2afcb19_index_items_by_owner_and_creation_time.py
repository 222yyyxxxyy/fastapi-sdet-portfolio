"""Index items by owner and descending creation time.

Revision ID: 4870d2afcb19
Revises: fe56fa70289e
"""

import sqlalchemy as sa
from alembic import op


revision = "4870d2afcb19"
down_revision = "fe56fa70289e"
branch_labels = None
depends_on = None

INDEX_NAME = "ix_item_owner_created_at_desc"


def upgrade() -> None:
    op.create_index(INDEX_NAME, "item", ["owner_id", sa.text("created_at DESC")], schema="public")


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="item", schema="public")
