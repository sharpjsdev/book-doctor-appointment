"""
Customer & Appointment models — core booking data.
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class AppointmentStatus(str, PyEnum):
    pending = "pending"
    confirmed = "confirmed"
    cancelled = "cancelled"
    completed = "completed"
    no_show = "no_show"
    rescheduled = "rescheduled"


class AppointmentSource(str, PyEnum):
    voice = "voice"
    website = "website"
    dashboard = "dashboard"
    whatsapp = "whatsapp"
    manual = "manual"


class ActorType(str, PyEnum):
    customer = "customer"
    staff = "staff"
    system = "system"
    ai_agent = "ai_agent"


# ── Customer ──────────────────────────────────────────────────────────────────

class Customer(BaseModel):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "phone", name="uq_tenant_customer_phone"),
        Index("ix_customers_tenant_phone", "tenant_id", "phone"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))        # E.164 format
    email: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)

    appointments: Mapped[list["Appointment"]] = relationship(back_populates="customer")


# ── Appointment ───────────────────────────────────────────────────────────────

class Appointment(BaseModel):
    __tablename__ = "appointments"
    __table_args__ = (
        Index("ix_appointments_tenant_starts", "tenant_id", "starts_at"),
        Index("ix_appointments_tenant_staff_starts", "tenant_id", "staff_id", "starts_at"),
        Index("ix_appointments_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    staff_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="SET NULL"), nullable=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, native_enum=False), nullable=False, default=AppointmentStatus.pending
    )
    source: Mapped[AppointmentSource] = mapped_column(
        Enum(AppointmentSource, native_enum=False), default=AppointmentSource.dashboard
    )
    booking_reference: Mapped[str | None] = mapped_column(String(20), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)

    customer: Mapped["Customer"] = relationship(back_populates="appointments")
    events: Mapped[list["AppointmentEvent"]] = relationship(back_populates="appointment")


# ── AppointmentEvent (audit trail) ───────────────────────────────────────────

class AppointmentEvent(BaseModel):
    __tablename__ = "appointment_events"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    appointment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    old_values: Mapped[dict | None] = mapped_column(JSONB)
    new_values: Mapped[dict | None] = mapped_column(JSONB)
    actor_type: Mapped[ActorType] = mapped_column(Enum(ActorType, native_enum=False), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(255))

    appointment: Mapped["Appointment"] = relationship(back_populates="events")


# ── AppointmentHold (temporary slot reservation) ──────────────────────────────

class HoldStatus(str, PyEnum):
    active = "active"
    expired = "expired"
    released = "released"
    converted = "converted"


class AppointmentHold(BaseModel):
    __tablename__ = "appointment_holds"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="SET NULL"), nullable=True
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[HoldStatus] = mapped_column(Enum(HoldStatus, native_enum=False), default=HoldStatus.active)
    session_id: Mapped[str | None] = mapped_column(String(255))   # voice call session
