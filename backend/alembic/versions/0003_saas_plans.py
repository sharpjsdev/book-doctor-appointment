"""Add saas_plans table and seed default plans

Revision ID: 0003_saas_plans
Revises: 0002_superadmin_and_plan
Create Date: 2026-11-28

"""
import uuid
from typing import Sequence, Union
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

revision: str = "0003_saas_plans"
down_revision: Union[str, None] = "0002_superadmin_and_plan"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saas_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_monthly", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("billing_cycle", sa.String(length=20), nullable=False, server_default="monthly"),
        sa.Column("max_doctors", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("max_agents", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_monthly_calls", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("code", name="uq_saas_plans_code"),
    )
    op.create_index("ix_saas_plans_code", "saas_plans", ["code"], unique=True)

    saas_plans_tbl = sa.table(
        "saas_plans",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("price_monthly", sa.Integer),
        sa.column("billing_cycle", sa.String),
        sa.column("max_doctors", sa.Integer),
        sa.column("max_agents", sa.Integer),
        sa.column("max_monthly_calls", sa.Integer),
        sa.column("features", postgresql.JSONB),
        sa.column("is_active", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )

    op.bulk_insert(
        saas_plans_tbl,
        [
            {
                "id": uuid.uuid4(),
                "code": "starter",
                "name": "Starter",
                "description": "Ideal for solo doctor clinics starting with AI voice reception.",
                "price_monthly": 0,
                "billing_cycle": "monthly",
                "max_doctors": 2,
                "max_agents": 1,
                "max_monthly_calls": 300,
                "features": ["Hindi & English AI Voice", "Public Patient Portal", "Smart Slot Booking"],
                "is_active": True,
                "sort_order": 1,
            },
            {
                "id": uuid.uuid4(),
                "code": "growth",
                "name": "Growth",
                "description": "For multi-doctor clinics needing higher call volume and multiple receptionists.",
                "price_monthly": 2999,
                "billing_cycle": "monthly",
                "max_doctors": 10,
                "max_agents": 3,
                "max_monthly_calls": 1500,
                "features": ["Everything in Starter", "Up to 10 Doctors", "Priority Voice Latency", "Analytics Reports"],
                "is_active": True,
                "sort_order": 2,
            },
            {
                "id": uuid.uuid4(),
                "code": "enterprise",
                "name": "Enterprise",
                "description": "Full-scale hospital & polyclinic suite with high concurrency limits.",
                "price_monthly": 7999,
                "billing_cycle": "monthly",
                "max_doctors": 100,
                "max_agents": 10,
                "max_monthly_calls": 10000,
                "features": ["Everything in Growth", "100 Doctors", "10 AI Voice Agents", "Dedicated Onboarding"],
                "is_active": True,
                "sort_order": 3,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_saas_plans_code", table_name="saas_plans")
    op.drop_table("saas_plans")
