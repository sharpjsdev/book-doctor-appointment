"""
Appointment routes v2 – powered by AppointmentEngine for atomic operations.
Now includes customer_name and customer_phone in list responses.
"""
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.appointment import (
    Appointment, AppointmentSource, AppointmentStatus, Customer,
)
from app.models.staff import Staff, Service
from app.services.appointment_engine import AppointmentEngine, BookingError
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/appointments", tags=["appointments"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class CustomerIn(BaseModel):
    full_name: str
    phone: str | None = None
    email: str | None = None


class AppointmentIn(BaseModel):
    service_id: uuid.UUID
    staff_id: uuid.UUID | None = None
    starts_at: datetime
    ends_at: datetime
    customer: CustomerIn
    source: AppointmentSource = AppointmentSource.dashboard
    notes: str | None = None
    hold_id: uuid.UUID | None = None


class AppointmentOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    customer_id: uuid.UUID
    service_id: uuid.UUID
    staff_id: uuid.UUID | None
    starts_at: datetime
    ends_at: datetime
    status: AppointmentStatus
    source: AppointmentSource
    booking_reference: str | None
    notes: str | None
    # Enriched fields – populated by list/get queries
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    doctor_name: Optional[str] = None
    service_name: Optional[str] = None
    model_config = {"from_attributes": True}


class RescheduleIn(BaseModel):
    starts_at: datetime
    ends_at: datetime


class CancelIn(BaseModel):
    reason: str | None = None


# ── Helper: enrich a list of appointments with customer + doctor + service ───

async def _enrich(appts: list[Appointment], db: AsyncSession) -> list[AppointmentOut]:
    if not appts:
        return []

    # Collect unique IDs to fetch in bulk
    cust_ids = {a.customer_id for a in appts}
    staff_ids = {a.staff_id for a in appts if a.staff_id}
    svc_ids = {a.service_id for a in appts}

    customers: dict[uuid.UUID, Customer] = {}
    if cust_ids:
        res = await db.execute(select(Customer).where(Customer.id.in_(cust_ids)))
        for c in res.scalars().all():
            customers[c.id] = c

    doctors: dict[uuid.UUID, Staff] = {}
    if staff_ids:
        res = await db.execute(select(Staff).where(Staff.id.in_(staff_ids)))
        for s in res.scalars().all():
            doctors[s.id] = s

    services: dict[uuid.UUID, Service] = {}
    if svc_ids:
        res = await db.execute(select(Service).where(Service.id.in_(svc_ids)))
        for s in res.scalars().all():
            services[s.id] = s

    out = []
    for a in appts:
        item = AppointmentOut.model_validate(a)
        cust = customers.get(a.customer_id)
        if cust:
            item.customer_name = cust.full_name
            item.customer_phone = cust.phone
        doc = doctors.get(a.staff_id) if a.staff_id else None
        if doc:
            item.doctor_name = doc.name
        svc = services.get(a.service_id)
        if svc:
            item.service_name = svc.name
        out.append(item)
    return out


# ── Routes ───────────────────────────────────────────────────────────────────

@router.post("", response_model=APIResponse[AppointmentOut])
async def create_appointment(
    body: AppointmentIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    """Atomically checks slot availability and creates the appointment."""
    engine = AppointmentEngine(db)

    customer = await engine.get_or_create_customer(
        tenant_id=ctx.tenant_id,
        full_name=body.customer.full_name,
        phone=body.customer.phone,
        email=body.customer.email,
    )

    try:
        appt = await engine.create_appointment(
            tenant_id=ctx.tenant_id,
            customer_id=customer.id,
            service_id=body.service_id,
            staff_id=body.staff_id,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            source=body.source,
            notes=body.notes,
            actor_id=str(ctx.user.id),
            hold_id=body.hold_id,
        )
        enriched = await _enrich([appt], db)
        return APIResponse.ok(enriched[0], "Appointment booked successfully")
    except BookingError as e:
        return APIResponse.fail(e.code, e.message, e.retryable)


@router.get("", response_model=APIResponse[list[AppointmentOut]])
async def list_appointments(
    ctx: CurrentTenant,
    status: str | None = None,
    staff_id: uuid.UUID | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    q = select(Appointment).where(Appointment.tenant_id == ctx.tenant_id)
    if status:
        q = q.where(Appointment.status == status)
    if staff_id:
        q = q.where(Appointment.staff_id == staff_id)
    if date_from:
        q = q.where(Appointment.starts_at >= datetime.fromisoformat(date_from))
    if date_to:
        q = q.where(Appointment.starts_at <= datetime.fromisoformat(date_to))
    result = await db.execute(q.order_by(Appointment.starts_at.desc()))
    appts = list(result.scalars().all())
    enriched = await _enrich(appts, db)
    return APIResponse.ok(enriched)


@router.get("/{appointment_id}", response_model=APIResponse[AppointmentOut])
async def get_appointment(
    appointment_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.tenant_id == ctx.tenant_id,
        )
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    enriched = await _enrich([appt], db)
    return APIResponse.ok(enriched[0])


@router.post("/{appointment_id}/reschedule", response_model=APIResponse[AppointmentOut])
async def reschedule_appointment(
    appointment_id: uuid.UUID,
    body: RescheduleIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    engine = AppointmentEngine(db)
    try:
        appt = await engine.reschedule_appointment(
            tenant_id=ctx.tenant_id,
            appointment_id=appointment_id,
            new_starts_at=body.starts_at,
            new_ends_at=body.ends_at,
            actor_id=str(ctx.user.id),
        )
        enriched = await _enrich([appt], db)
        return APIResponse.ok(enriched[0], "Appointment rescheduled")
    except BookingError as e:
        return APIResponse.fail(e.code, e.message, e.retryable)


@router.post("/{appointment_id}/cancel", response_model=APIResponse[AppointmentOut])
async def cancel_appointment(
    appointment_id: uuid.UUID,
    body: CancelIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    engine = AppointmentEngine(db)
    try:
        appt = await engine.cancel_appointment(
            tenant_id=ctx.tenant_id,
            appointment_id=appointment_id,
            actor_id=str(ctx.user.id),
            reason=body.reason,
        )
        enriched = await _enrich([appt], db)
        return APIResponse.ok(enriched[0], "Appointment cancelled")
    except BookingError as e:
        return APIResponse.fail(e.code, e.message, e.retryable)


@router.post("/{appointment_id}/confirm", response_model=APIResponse[AppointmentOut])
async def confirm_appointment(
    appointment_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(
            Appointment.id == appointment_id, Appointment.tenant_id == ctx.tenant_id
        )
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    appt.status = AppointmentStatus.confirmed
    await db.commit()
    await db.refresh(appt)
    enriched = await _enrich([appt], db)
    return APIResponse.ok(enriched[0])


@router.post("/{appointment_id}/complete", response_model=APIResponse[AppointmentOut])
async def complete_appointment(
    appointment_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(
            Appointment.id == appointment_id, Appointment.tenant_id == ctx.tenant_id
        )
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Not found")
    appt.status = AppointmentStatus.completed
    await db.commit()
    await db.refresh(appt)
    enriched = await _enrich([appt], db)
    return APIResponse.ok(enriched[0])


@router.post("/{appointment_id}/no-show", response_model=APIResponse[AppointmentOut])
async def no_show(
    appointment_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(
            Appointment.id == appointment_id, Appointment.tenant_id == ctx.tenant_id
        )
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="Not found")
    appt.status = AppointmentStatus.no_show
    await db.commit()
    await db.refresh(appt)
    enriched = await _enrich([appt], db)
    return APIResponse.ok(enriched[0])
