"""Add is_superadmin on users and plan on tenants

Revision ID: 0002_superadmin_and_plan
Revises: 0001_initial
Create Date: 2026-11-28

"""
from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "0002_superadmin_and_plan"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_superadmin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "tenants",
        sa.Column("plan", sa.String(length=50), nullable=False, server_default="starter"),
    )


def downgrade() -> None:
    op.drop_column("tenants", "plan")
    op.drop_column("users", "is_superadmin")
