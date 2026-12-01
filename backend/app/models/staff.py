"""
Staff & Service models — clinic-first (doctor, specialization).
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class StaffType(str, PyEnum):
    doctor = "doctor"
    stylist = "stylist"      # for future salon support
    assistant = "assistant"


class ServiceCategory(str, PyEnum):
    # Clinic categories
    consultation = "consultation"
    follow_up = "follow_up"
    procedure = "procedure"
    diagnostic = "diagnostic"
    # Salon categories (future)
    hair = "hair"
    skin = "skin"
    nails = "nails"
    makeup = "makeup"


# ── Service ───────────────────────────────────────────────────────────────────

class Service(BaseModel):
    __tablename__ = "services"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[float | None] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=0)
    category: Mapped[ServiceCategory] = mapped_column(
        Enum(ServiceCategory, native_enum=False), default=ServiceCategory.consultation
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    staff_services: Mapped[list["StaffService"]] = relationship(back_populates="service")


# ── Staff ─────────────────────────────────────────────────────────────────────

class Staff(BaseModel):
    __tablename__ = "staff"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    staff_type: Mapped[StaffType] = mapped_column(Enum(StaffType, native_enum=False), nullable=False, default=StaffType.doctor)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Doctor-specific (nullable for non-doctors)
    specialization: Mapped[str | None] = mapped_column(String(255))
    registration_number: Mapped[str | None] = mapped_column(String(100))  # never exposed publicly

    # Relationships
    staff_services: Mapped[list["StaffService"]] = relationship(back_populates="staff")
    schedules: Mapped[list["StaffSchedule"]] = relationship(back_populates="staff")
    breaks: Mapped[list["StaffBreak"]] = relationship(back_populates="staff")
    leaves: Mapped[list["StaffLeave"]] = relationship(back_populates="staff")


# ── Staff ↔ Service mapping ───────────────────────────────────────────────────

class StaffService(BaseModel):
    __tablename__ = "staff_services"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )

    staff: Mapped["Staff"] = relationship(back_populates="staff_services")
    service: Mapped["Service"] = relationship(back_populates="staff_services")


# ── Staff Schedule ────────────────────────────────────────────────────────────

class StaffSchedule(BaseModel):
    __tablename__ = "staff_schedules"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="CASCADE"), nullable=False
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)   # 0=Mon, 6=Sun
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)   # "09:00"
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)     # "17:00"

    staff: Mapped["Staff"] = relationship(back_populates="schedules")


# ── Staff Break ───────────────────────────────────────────────────────────────

class StaffBreak(BaseModel):
    __tablename__ = "staff_breaks"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="CASCADE"), nullable=False
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[str] = mapped_column(String(5), nullable=False)
    end_time: Mapped[str] = mapped_column(String(5), nullable=False)

    staff: Mapped["Staff"] = relationship(back_populates="breaks")


# ── Staff Leave ───────────────────────────────────────────────────────────────

class StaffLeave(BaseModel):
    __tablename__ = "staff_leaves"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("staff.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255))

    staff: Mapped["Staff"] = relationship(back_populates="leaves")
