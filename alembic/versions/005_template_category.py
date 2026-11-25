"""add category to templates

Revision ID: 005
Revises: 004
Create Date: 2026-11-25

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "templates",
        sa.Column("category", sa.String(length=100), nullable=True),
    )
    op.create_index("ix_templates_category", "templates", ["category"])


def downgrade() -> None:
    op.drop_index("ix_templates_category", table_name="templates")
    op.drop_column("templates", "category")
