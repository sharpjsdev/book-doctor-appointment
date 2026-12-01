"""
Tenant & User models — multi-tenant foundation.
"""
import uuid
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class BusinessType(str, PyEnum):
    clinic = "clinic"
    salon = "salon"


class TenantStatus(str, PyEnum):
    active = "active"
    suspended = "suspended"
    trial = "trial"


class MemberRole(str, PyEnum):
    super_admin = "super_admin"
    owner = "owner"
    manager = "manager"
    receptionist = "receptionist"
    staff = "staff"
    doctor = "doctor"


class MemberStatus(str, PyEnum):
    active = "active"
    invited = "invited"
    inactive = "inactive"


# ── Tenant ───────────────────────────────────────────────────────────────────

class Tenant(BaseModel):
    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    business_type: Mapped[BusinessType] = mapped_column(
        Enum(BusinessType, native_enum=False), nullable=False, default=BusinessType.clinic
    )
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    status: Mapped[TenantStatus] = mapped_column(
        Enum(TenantStatus, native_enum=False), nullable=False, default=TenantStatus.trial
    )
    plan: Mapped[str] = mapped_column(String(50), nullable=False, default="starter")

    # Relationships
    settings: Mapped["TenantSettings"] = relationship(back_populates="tenant", uselist=False)
    memberships: Mapped[list["TenantMembership"]] = relationship(back_populates="tenant")


class TenantSettings(BaseModel):
    __tablename__ = "tenant_settings"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), unique=True
    )
    default_language: Mapped[str] = mapped_column(String(10), default="hi")
    booking_rules: Mapped[dict] = mapped_column(JSONB, default=dict)
    notification_settings: Mapped[dict] = mapped_column(JSONB, default=dict)

    tenant: Mapped["Tenant"] = relationship(back_populates="settings")


# ── User ─────────────────────────────────────────────────────────────────────

class User(BaseModel):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    memberships: Mapped[list["TenantMembership"]] = relationship(back_populates="user")


# ── TenantMembership ──────────────────────────────────────────────────────────

class TenantMembership(BaseModel):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_user"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[MemberRole] = mapped_column(Enum(MemberRole, native_enum=False), nullable=False)
    status: Mapped[MemberStatus] = mapped_column(
        Enum(MemberStatus, native_enum=False), default=MemberStatus.active, nullable=False
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships")


# ── SaasPlan ──────────────────────────────────────────────────────────────────

class SaasPlan(BaseModel):
    __tablename__ = "saas_plans"

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price_monthly: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly", nullable=False)
    max_doctors: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    max_agents: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_monthly_calls: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    features: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
