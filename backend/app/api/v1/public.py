"""
Public clinic & patient voice session routes (no login required).
Exposes only non-sensitive clinic metadata and VAPI_PUBLIC_KEY for browser mic calling.
"""
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.agent import Agent, AgentStatus
from app.models.business import BusinessHours, BusinessProfile
from app.models.staff import Service, Staff
from app.models.tenant import Tenant, TenantStatus

router = APIRouter(prefix="/public", tags=["public"])


class PublicVoiceSessionIn(BaseModel):
    tenant_id: uuid.UUID


@router.get("/clinics", response_model=APIResponse[list[dict]])
async def list_public_clinics(db: AsyncSession = Depends(get_db)):
    """Return active clinics with public hours, doctors, services, and voice availability."""
    ten_res = await db.execute(
        select(Tenant).where(Tenant.status == TenantStatus.active).order_by(Tenant.created_at)
    )
    tenants = list(ten_res.scalars().all())
    clinics: list[dict] = []

    for t in tenants:
        prof = (
            await db.execute(select(BusinessProfile).where(BusinessProfile.tenant_id == t.id))
        ).scalar_one_or_none()

        hrs = (
            await db.execute(
                select(BusinessHours)
                .where(BusinessHours.tenant_id == t.id)
                .order_by(BusinessHours.weekday, BusinessHours.opens_at)
            )
        ).scalars().all()

        docs = (
            await db.execute(
                select(Staff).where(Staff.tenant_id == t.id, Staff.is_active == True)
            )
        ).scalars().all()

        svcs = (
            await db.execute(
                select(Service).where(Service.tenant_id == t.id, Service.is_active == True)
            )
        ).scalars().all()

        agent = (
            await db.execute(
                select(Agent)
                .where(
                    Agent.tenant_id == t.id,
                    Agent.status == AgentStatus.active,
                    Agent.provider_assistant_id.is_not(None),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

        clinics.append({
            "id": str(t.id),
            "name": prof.display_name if prof else t.name,
            "slug": t.slug,
            "business_type": t.business_type.value if hasattr(t.business_type, "value") else str(t.business_type),
            "city": prof.city if prof else None,
            "address": prof.address if prof else None,
            "phone": prof.phone if prof else None,
            "description": prof.description if prof else None,
            "voice_ready": bool(agent and agent.provider_assistant_id and settings.VAPI_PUBLIC_KEY),
            "hours": [
                {
                    "weekday": h.weekday,
                    "opens_at": h.opens_at,
                    "closes_at": h.closes_at,
                    "is_closed": h.is_closed,
                }
                for h in hrs
            ],
            "doctors": [
                {
                    "name": d.name,
                    "specialization": d.specialization,
                }
                for d in docs
            ],
            "services": [
                {
                    "name": s.name,
                    "price": float(s.price) if s.price is not None else None,
                    "duration_minutes": s.duration_minutes,
                }
                for s in svcs
            ],
        })

    return APIResponse.ok(clinics)


@router.post("/voice/session", response_model=APIResponse[dict])
async def create_public_voice_session(
    body: PublicVoiceSessionIn,
    db: AsyncSession = Depends(get_db),
):
    """Issue a public browser call config for a selected clinic's active AI receptionist."""
    tenant = (
        await db.execute(
            select(Tenant).where(Tenant.id == body.tenant_id, Tenant.status == TenantStatus.active)
        )
    ).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Clinic not found")

    agent = (
        await db.execute(
            select(Agent)
            .where(
                Agent.tenant_id == tenant.id,
                Agent.status == AgentStatus.active,
                Agent.provider_assistant_id.is_not(None),
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    if not agent or not agent.provider_assistant_id:
        return APIResponse.fail("ASSISTANT_NOT_READY", "AI Receptionist is not active for this clinic yet")
    if not settings.VAPI_PUBLIC_KEY:
        return APIResponse.fail("VOICE_NOT_CONFIGURED", "Voice calling is not configured right now")

    return APIResponse.ok({
        "public_key": settings.VAPI_PUBLIC_KEY,
        "assistant_id": agent.provider_assistant_id,
        "clinic_name": tenant.name,
    })
