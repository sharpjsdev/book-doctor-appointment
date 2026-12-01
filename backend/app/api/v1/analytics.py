"""
Analytics API routes — clinic overview, call metrics, booking metrics.
"""
from sqlalchemy import func, select
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.agent import CallSession, CallStatus
from app.models.appointment import Appointment, AppointmentSource, AppointmentStatus
from app.models.staff import Service
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=APIResponse)
async def analytics_overview(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    # Total calls & handoffs
    calls_res = await db.execute(
        select(CallSession).where(CallSession.tenant_id == ctx.tenant_id)
    )
    calls = calls_res.scalars().all()
    total_calls = len(calls)
    transferred_calls = sum(1 for c in calls if c.status == CallStatus.transferred)
    ai_answered = sum(1 for c in calls if c.status in (CallStatus.completed, CallStatus.in_progress))

    # Appointments
    appts_res = await db.execute(
        select(Appointment).where(Appointment.tenant_id == ctx.tenant_id)
    )
    appts = appts_res.scalars().all()
    total_appts = len(appts)
    confirmed_or_completed = sum(
        1 for a in appts if a.status in (AppointmentStatus.confirmed, AppointmentStatus.completed)
    )
    cancelled = sum(1 for a in appts if a.status == AppointmentStatus.cancelled)
    no_shows = sum(1 for a in appts if a.status == AppointmentStatus.no_show)
    voice_bookings = sum(1 for a in appts if a.source == AppointmentSource.voice)

    # Estimated revenue from completed appointments
    rev_res = await db.execute(
        select(func.coalesce(func.sum(Service.price), 0))
        .select_from(Appointment)
        .join(Service, Service.id == Appointment.service_id)
        .where(
            Appointment.tenant_id == ctx.tenant_id,
            Appointment.status == AppointmentStatus.completed,
        )
    )
    estimated_revenue = float(rev_res.scalar() or 0)

    conversion_rate = round((voice_bookings / total_calls) * 100, 1) if total_calls > 0 else 0.0
    no_show_rate = round((no_shows / total_appts) * 100, 1) if total_appts > 0 else 0.0

    return APIResponse.ok({
        "total_calls": total_calls,
        "calls_answered_by_ai": ai_answered,
        "calls_transferred_to_human": transferred_calls,
        "total_appointments": total_appts,
        "confirmed_or_completed": confirmed_or_completed,
        "cancelled_appointments": cancelled,
        "no_show_count": no_shows,
        "no_show_rate": no_show_rate,
        "voice_bookings": voice_bookings,
        "booking_conversion_rate": conversion_rate,
        "estimated_revenue_inr": estimated_revenue,
    })


@router.get("/calls", response_model=APIResponse)
async def analytics_calls(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(CallSession.status, func.count(CallSession.id))
        .where(CallSession.tenant_id == ctx.tenant_id)
        .group_by(CallSession.status)
    )
    by_status = {str(row[0]): row[1] for row in res.all()}
    return APIResponse.ok({"by_status": by_status})


@router.get("/bookings", response_model=APIResponse)
async def analytics_bookings(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Appointment.source, func.count(Appointment.id))
        .where(Appointment.tenant_id == ctx.tenant_id)
        .group_by(Appointment.source)
    )
    by_source = {str(row[0]): row[1] for row in res.all()}
    return APIResponse.ok({"by_source": by_source})
