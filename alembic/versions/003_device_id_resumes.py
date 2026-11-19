"""resume device_id for mobile (no user login)

Revision ID: 003
Revises: 002
Create Date: 2026-11-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "resumes",
        sa.Column("device_id", sa.String(length=128), nullable=True),
    )
    op.execute("UPDATE resumes SET device_id = COALESCE(user_id::text, 'legacy') WHERE device_id IS NULL")
    op.alter_column("resumes", "device_id", nullable=False)
    op.create_index("ix_resumes_device_id", "resumes", ["device_id"])

    op.alter_column("resumes", "user_id", existing_type=sa.UUID(), nullable=True)
    # Drop CASCADE FK and recreate as SET NULL
    op.drop_constraint("resumes_user_id_fkey", "resumes", type_="foreignkey")
    op.create_foreign_key(
        "resumes_user_id_fkey",
        "resumes",
        "users",
        ["user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("resumes_user_id_fkey", "resumes", type_="foreignkey")
    op.create_foreign_key(
        "resumes_user_id_fkey",
        "resumes",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_index("ix_resumes_device_id", table_name="resumes")
    op.drop_column("resumes", "device_id")
