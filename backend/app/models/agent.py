"""
Voice agent & call session models.
"""
import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class AgentStatus(str, PyEnum):
    draft = "draft"
    active = "active"
    inactive = "inactive"


class CallDirection(str, PyEnum):
    inbound = "inbound"
    outbound = "outbound"
    browser = "browser"


class CallStatus(str, PyEnum):
    ringing = "ringing"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"
    transferred = "transferred"


# ── Agent ─────────────────────────────────────────────────────────────────────

class Agent(BaseModel):
    __tablename__ = "agents"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(50), default="vapi")
    provider_assistant_id: Mapped[str | None] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="hi")
    status: Mapped[AgentStatus] = mapped_column(Enum(AgentStatus, native_enum=False), default=AgentStatus.draft)

    versions: Mapped[list["AgentVersion"]] = relationship(back_populates="agent")
    phone_numbers: Mapped[list["AgentPhoneNumber"]] = relationship(back_populates="agent")


class AgentVersion(BaseModel):
    __tablename__ = "agent_versions"

    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    configuration: Mapped[dict] = mapped_column(JSONB, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    agent: Mapped["Agent"] = relationship(back_populates="versions")


class AgentPhoneNumber(BaseModel):
    __tablename__ = "agent_phone_numbers"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False
    )
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    provider_number_id: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    agent: Mapped["Agent"] = relationship(back_populates="phone_numbers")


# ── CallSession ───────────────────────────────────────────────────────────────

class CallSession(BaseModel):
    __tablename__ = "call_sessions"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True
    )
    provider_call_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    customer_phone: Mapped[str | None] = mapped_column(String(20))
    direction: Mapped[CallDirection] = mapped_column(Enum(CallDirection, native_enum=False), default=CallDirection.inbound)
    status: Mapped[CallStatus] = mapped_column(Enum(CallStatus, native_enum=False), default=CallStatus.ringing)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    events: Mapped[list["CallEvent"]] = relationship(back_populates="session")
    transcript: Mapped["CallTranscript | None"] = relationship(back_populates="session", uselist=False)


class CallEvent(BaseModel):
    __tablename__ = "call_events"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    call_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSONB)

    session: Mapped["CallSession"] = relationship(back_populates="events")


class CallTranscript(BaseModel):
    __tablename__ = "call_transcripts"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    call_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("call_sessions.id", ondelete="CASCADE"),
        unique=True, nullable=False
    )
    transcript: Mapped[str | None] = mapped_column(Text)
    recording_url: Mapped[str | None] = mapped_column(String(500))
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped["CallSession"] = relationship(back_populates="transcript")
