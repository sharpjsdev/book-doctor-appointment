"""
Availability search & slot hold API routes — Phase 2.
"""
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.tenant import MemberRole
from app.services.availability_engine import AvailabilityEngine, AvailabilityError
from app.services.appointment_engine import AppointmentEngine, BookingError
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/availability", tags=["availability"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class AvailabilitySearchRequest(BaseModel):
    service_id: uuid.UUID
    date: str = Field(..., description="YYYY-MM-DD", pattern=r"^\d{4}-\d{2}-\d{2}$")
    staff_id: uuid.UUID | None = None
    timezone: str = "Asia/Kolkata"


class SlotHoldRequest(BaseModel):
    service_id: uuid.UUID
    staff_id: uuid.UUID | None = None
    starts_at: datetime
    ends_at: datetime
    session_id: str | None = None
    hold_minutes: int = Field(default=5, ge=1, le=15)


class SlotHoldOut(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    expires_at: datetime
    status: str
    model_config = {"from_attributes": True}


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/search", response_model=APIResponse)
async def search_availability(
    body: AvailabilitySearchRequest,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns available appointment slots for a service on a given date.
    Used by both the dashboard (manual booking) and Vapi tool calls.
    """
    try:
        requested_date = date.fromisoformat(body.date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date format. Use YYYY-MM-DD")

    engine = AvailabilityEngine(db)
    try:
        result = await engine.get_available_slots(
            tenant_id=ctx.tenant_id,
            service_id=body.service_id,
            requested_date=requested_date,
            staff_id=body.staff_id,
            timezone_str=ctx.tenant.timezone,
        )
        return APIResponse.ok(result)
    except AvailabilityError as e:
        return APIResponse.fail(e.code, e.message)


@router.post("/hold", response_model=APIResponse[SlotHoldOut])
async def hold_slot(
    body: SlotHoldRequest,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    """
    Create a temporary slot hold (5 min default).
    Prevents race condition between checking and booking.
    """
    engine = AppointmentEngine(db)
    try:
        hold = await engine.create_hold(
            tenant_id=ctx.tenant_id,
            service_id=body.service_id,
            staff_id=body.staff_id,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            session_id=body.session_id,
            hold_minutes=body.hold_minutes,
        )
        await db.commit()
        return APIResponse.ok(SlotHoldOut.model_validate(hold), "Slot held temporarily")
    except BookingError as e:
        return APIResponse.fail(e.code, e.message, e.retryable)


@router.delete("/hold/{hold_id}", response_model=APIResponse[None])
async def release_hold(
    hold_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    engine = AppointmentEngine(db)
    await engine.release_hold(hold_id, ctx.tenant_id)
    await db.commit()
    return APIResponse.ok(None, "Hold released")
