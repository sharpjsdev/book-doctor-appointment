"""
Integrations, notifications, webhooks and audit logs.
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class IntegrationStatus(str, PyEnum):
    active = "active"
    inactive = "inactive"
    error = "error"


class NotificationChannel(str, PyEnum):
    whatsapp = "whatsapp"
    sms = "sms"
    email = "email"


class NotificationStatus(str, PyEnum):
    pending = "pending"
    sent = "sent"
    delivered = "delivered"
    failed = "failed"


class WebhookStatus(str, PyEnum):
    received = "received"
    processed = "processed"
    failed = "failed"


# ── TenantIntegration ─────────────────────────────────────────────────────────

class TenantIntegration(BaseModel):
    __tablename__ = "tenant_integrations"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    integration_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # Credentials encrypted at application layer — never plaintext
    encrypted_credentials: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[IntegrationStatus] = mapped_column(
        Enum(IntegrationStatus, native_enum=False), default=IntegrationStatus.inactive
    )


# ── Notification ──────────────────────────────────────────────────────────────

class Notification(BaseModel):
    __tablename__ = "notifications"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[NotificationChannel] = mapped_column(Enum(NotificationChannel, native_enum=False), nullable=False)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus, native_enum=False), default=NotificationStatus.pending
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    message_body: Mapped[str | None] = mapped_column(Text)


# ── WebhookEvent ──────────────────────────────────────────────────────────────

class WebhookEvent(BaseModel):
    __tablename__ = "webhook_events"

    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    event_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[WebhookStatus] = mapped_column(Enum(WebhookStatus, native_enum=False), default=WebhookStatus.received)


# ── AuditLog ──────────────────────────────────────────────────────────────────

class AuditLog(BaseModel):
    __tablename__ = "audit_logs"

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True
    )
    actor_id: Mapped[str | None] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(100))
    entity_id: Mapped[str | None] = mapped_column(String(255))
    meta_data: Mapped[dict | None] = mapped_column("metadata", JSONB)
