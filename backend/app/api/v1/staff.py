"""
Staff / Doctor management routes — clinic-first.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.staff import (
    Staff, StaffBreak, StaffLeave, StaffSchedule, StaffService, StaffType
)
from app.models.tenant import MemberRole
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/staff", tags=["staff"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class StaffIn(BaseModel):
    name: str
    phone: str | None = None
    email: str | None = None
    staff_type: StaffType = StaffType.doctor
    specialization: str | None = None
    is_active: bool = True


class StaffOut(StaffIn):
    id: uuid.UUID
    tenant_id: uuid.UUID
    service_ids: list[uuid.UUID] = []
    # registration_number intentionally omitted from output
    model_config = {"from_attributes": True}


class ScheduleIn(BaseModel):
    weekday: int
    start_time: str
    end_time: str


class ScheduleOut(ScheduleIn):
    id: uuid.UUID
    model_config = {"from_attributes": True}


class BreakIn(BaseModel):
    weekday: int
    start_time: str
    end_time: str


class BreakOut(BreakIn):
    id: uuid.UUID
    model_config = {"from_attributes": True}


class LeaveIn(BaseModel):
    starts_at: str   # ISO datetime
    ends_at: str
    reason: str | None = None


class LeaveOut(LeaveIn):
    id: uuid.UUID
    model_config = {"from_attributes": True}


class AssignServicesIn(BaseModel):
    service_ids: list[uuid.UUID]


# ── Staff CRUD ────────────────────────────────────────────────────────────────

async def _enrich_staff(staff_list: list[Staff], tenant_id: uuid.UUID, db: AsyncSession) -> list[StaffOut]:
    if not staff_list:
        return []
    res = await db.execute(
        select(StaffService).where(
            StaffService.tenant_id == tenant_id,
            StaffService.staff_id.in_([s.id for s in staff_list]),
        )
    )
    by_staff: dict[uuid.UUID, list[uuid.UUID]] = {}
    for ss in res.scalars().all():
        by_staff.setdefault(ss.staff_id, []).append(ss.service_id)
    out = []
    for s in staff_list:
        item = StaffOut.model_validate(s)
        item.service_ids = by_staff.get(s.id, [])
        out.append(item)
    return out


@router.get("", response_model=APIResponse[list[StaffOut]])
async def list_staff(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Staff).where(Staff.tenant_id == ctx.tenant_id, Staff.is_active == True)
    )
    return APIResponse.ok(await _enrich_staff(list(result.scalars().all()), ctx.tenant_id, db))


@router.post("", response_model=APIResponse[StaffOut])
async def create_staff(
    body: StaffIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    staff = Staff(tenant_id=ctx.tenant_id, **body.model_dump())
    db.add(staff)
    await db.flush()
    await db.refresh(staff)
    return APIResponse.ok(StaffOut.model_validate(staff), "Staff member added")


@router.get("/{staff_id}", response_model=APIResponse[StaffOut])
async def get_staff(staff_id: uuid.UUID, ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Staff).where(Staff.id == staff_id, Staff.tenant_id == ctx.tenant_id)
    )
    staff = result.scalar_one_or_none()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff not found")
    return APIResponse.ok((await _enrich_staff([staff], ctx.tenant_id, db))[0])


@router.patch("/{staff_id}", response_model=APIResponse[StaffOut])
async def update_staff(
    staff_id: uuid.UUID,
    body: StaffIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(Staff).where(Staff.id == staff_id, Staff.tenant_id == ctx.tenant_id)
    )
    staff = result.scalar_one_or_none()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(staff, k, v)
    await db.flush()
    await db.refresh(staff)
    return APIResponse.ok((await _enrich_staff([staff], ctx.tenant_id, db))[0])


@router.delete("/{staff_id}", response_model=APIResponse[None])
async def deactivate_staff(
    staff_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(Staff).where(Staff.id == staff_id, Staff.tenant_id == ctx.tenant_id)
    )
    staff = result.scalar_one_or_none()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff not found")
    staff.is_active = False
    return APIResponse.ok(None, "Staff deactivated")


# ── Schedules ─────────────────────────────────────────────────────────────────

@router.get("/{staff_id}/schedules", response_model=APIResponse[list[ScheduleOut]])
async def get_schedules(
    staff_id: uuid.UUID, ctx: CurrentTenant, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(StaffSchedule).where(
            StaffSchedule.staff_id == staff_id,
            StaffSchedule.tenant_id == ctx.tenant_id,
        )
    )
    return APIResponse.ok([ScheduleOut.model_validate(s) for s in result.scalars().all()])


@router.post("/{staff_id}/schedules", response_model=APIResponse[list[ScheduleOut]])
async def set_schedules(
    staff_id: uuid.UUID,
    body: list[ScheduleIn],
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    await db.execute(
        delete(StaffSchedule).where(
            StaffSchedule.staff_id == staff_id, StaffSchedule.tenant_id == ctx.tenant_id
        )
    )
    new_schedules = []
    for s in body:
        sched = StaffSchedule(
            tenant_id=ctx.tenant_id, staff_id=staff_id, **s.model_dump()
        )
        db.add(sched)
        new_schedules.append(sched)
    await db.flush()
    for s in new_schedules:
        await db.refresh(s)
    return APIResponse.ok([ScheduleOut.model_validate(s) for s in new_schedules])


# ── Breaks ────────────────────────────────────────────────────────────────────

@router.get("/{staff_id}/breaks", response_model=APIResponse[list[BreakOut]])
async def get_breaks(
    staff_id: uuid.UUID, ctx: CurrentTenant, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(StaffBreak).where(
            StaffBreak.staff_id == staff_id, StaffBreak.tenant_id == ctx.tenant_id
        )
    )
    return APIResponse.ok([BreakOut.model_validate(b) for b in result.scalars().all()])


@router.post("/{staff_id}/breaks", response_model=APIResponse[list[BreakOut]])
async def set_breaks(
    staff_id: uuid.UUID,
    body: list[BreakIn],
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    await db.execute(
        delete(StaffBreak).where(
            StaffBreak.staff_id == staff_id, StaffBreak.tenant_id == ctx.tenant_id
        )
    )
    new_breaks = []
    for b in body:
        brk = StaffBreak(tenant_id=ctx.tenant_id, staff_id=staff_id, **b.model_dump())
        db.add(brk)
        new_breaks.append(brk)
    await db.flush()
    for b in new_breaks:
        await db.refresh(b)
    return APIResponse.ok([BreakOut.model_validate(b) for b in new_breaks])


# ── Leaves ────────────────────────────────────────────────────────────────────

@router.get("/{staff_id}/leaves", response_model=APIResponse[list[LeaveOut]])
async def get_leaves(
    staff_id: uuid.UUID, ctx: CurrentTenant, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(StaffLeave).where(
            StaffLeave.staff_id == staff_id, StaffLeave.tenant_id == ctx.tenant_id
        )
    )
    return APIResponse.ok([LeaveOut.model_validate(l) for l in result.scalars().all()])


@router.post("/{staff_id}/leaves", response_model=APIResponse[LeaveOut])
async def add_leave(
    staff_id: uuid.UUID,
    body: LeaveIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager, MemberRole.doctor)
    leave = StaffLeave(tenant_id=ctx.tenant_id, staff_id=staff_id, **body.model_dump())
    db.add(leave)
    await db.flush()
    await db.refresh(leave)
    return APIResponse.ok(LeaveOut.model_validate(leave))


# ── Service Assignments ───────────────────────────────────────────────────────

@router.post("/{staff_id}/services", response_model=APIResponse[None])
async def assign_services(
    staff_id: uuid.UUID,
    body: AssignServicesIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    # Remove existing
    await db.execute(
        delete(StaffService).where(
            StaffService.staff_id == staff_id, StaffService.tenant_id == ctx.tenant_id
        )
    )
    for svc_id in body.service_ids:
        ss = StaffService(tenant_id=ctx.tenant_id, staff_id=staff_id, service_id=svc_id)
        db.add(ss)
    return APIResponse.ok(None, f"{len(body.service_ids)} services assigned")
