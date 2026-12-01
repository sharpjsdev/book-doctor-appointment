"""
Business profile, hours and holiday routes.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.business import BusinessHoliday, BusinessHours, BusinessProfile
from app.models.tenant import MemberRole
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/business", tags=["business"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class ProfileIn(BaseModel):
    display_name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    city: str | None = None
    description: str | None = None


class ProfileOut(ProfileIn):
    id: uuid.UUID
    tenant_id: uuid.UUID
    model_config = {"from_attributes": True}


class HoursIn(BaseModel):
    weekday: int   # 0=Mon, 6=Sun
    opens_at: str | None = None
    closes_at: str | None = None
    is_closed: bool = False


class HoursOut(HoursIn):
    id: uuid.UUID
    model_config = {"from_attributes": True}


class HolidayIn(BaseModel):
    holiday_date: str   # YYYY-MM-DD
    reason: str | None = None


class HolidayOut(HolidayIn):
    id: uuid.UUID
    model_config = {"from_attributes": True}


# ── Profile ───────────────────────────────────────────────────────────────────

@router.get("/profile", response_model=APIResponse[ProfileOut | None])
async def get_profile(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(BusinessProfile).where(BusinessProfile.tenant_id == ctx.tenant_id)
    )
    profile = result.scalar_one_or_none()
    return APIResponse.ok(ProfileOut.model_validate(profile) if profile else None)


@router.post("/profile", response_model=APIResponse[ProfileOut])
async def upsert_profile(
    body: ProfileIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(BusinessProfile).where(BusinessProfile.tenant_id == ctx.tenant_id)
    )
    profile = result.scalar_one_or_none()
    if profile:
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(profile, k, v)
    else:
        profile = BusinessProfile(tenant_id=ctx.tenant_id, **body.model_dump())
        db.add(profile)
    await db.flush()
    await db.refresh(profile)
    return APIResponse.ok(ProfileOut.model_validate(profile))


# ── Hours ─────────────────────────────────────────────────────────────────────

@router.get("/hours", response_model=APIResponse[list[HoursOut]])
async def get_hours(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(BusinessHours).where(BusinessHours.tenant_id == ctx.tenant_id)
    )
    hours = result.scalars().all()
    return APIResponse.ok([HoursOut.model_validate(h) for h in hours])


@router.post("/hours", response_model=APIResponse[list[HoursOut]])
async def set_hours(
    body: list[HoursIn],
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    # Delete existing and replace
    result = await db.execute(
        select(BusinessHours).where(BusinessHours.tenant_id == ctx.tenant_id)
    )
    for h in result.scalars().all():
        await db.delete(h)

    new_hours = []
    for h in body:
        bh = BusinessHours(tenant_id=ctx.tenant_id, **h.model_dump())
        db.add(bh)
        new_hours.append(bh)
    await db.flush()
    for h in new_hours:
        await db.refresh(h)
    return APIResponse.ok([HoursOut.model_validate(h) for h in new_hours])


# ── Holidays ─────────────────────────────────────────────────────────────────

@router.get("/holidays", response_model=APIResponse[list[HolidayOut]])
async def get_holidays(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(BusinessHoliday).where(BusinessHoliday.tenant_id == ctx.tenant_id)
    )
    return APIResponse.ok([HolidayOut.model_validate(h) for h in result.scalars().all()])


@router.post("/holidays", response_model=APIResponse[HolidayOut])
async def add_holiday(
    body: HolidayIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    holiday = BusinessHoliday(tenant_id=ctx.tenant_id, **body.model_dump())
    db.add(holiday)
    await db.flush()
    await db.refresh(holiday)
    return APIResponse.ok(HolidayOut.model_validate(holiday))


@router.delete("/holidays/{holiday_id}", response_model=APIResponse[None])
async def delete_holiday(
    holiday_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(BusinessHoliday).where(
            BusinessHoliday.id == holiday_id,
            BusinessHoliday.tenant_id == ctx.tenant_id,
        )
    )
    holiday = result.scalar_one_or_none()
    if not holiday:
        raise HTTPException(status_code=404, detail="Holiday not found")
    await db.delete(holiday)
    return APIResponse.ok(None, "Holiday deleted")
