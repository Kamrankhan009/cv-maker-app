"""indexes, export expiry for scale/security hardening

Revision ID: 004
Revises: 003
Create Date: 2026-11-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "exports",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE exports SET expires_at = created_at + interval '72 hours' WHERE expires_at IS NULL"
    )
    op.alter_column("exports", "expires_at", nullable=False)
    op.create_index("ix_exports_expires_at", "exports", ["expires_at"])

    op.create_index(
        "ix_templates_status_created_at",
        "templates",
        ["status", "created_at"],
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_templates_tags_gin ON templates USING GIN (tags)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_templates_tags_gin")
    op.drop_index("ix_templates_status_created_at", table_name="templates")
    op.drop_index("ix_exports_expires_at", table_name="exports")
    op.drop_column("exports", "expires_at")
