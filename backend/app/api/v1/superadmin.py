"""
Superadmin routes (SaaS Platform Level) — completely separate from clinic accounts.
- Clinics: view all clinics, plans, owners, metrics, register clinic with owner login, update, activate/deactivate, delete
- SaaS Plans: create, edit, enable/disable, and delete subscription plans with doctor/agent/call quotas
- Clinic Owners: view and activate/suspend clinic owner accounts
- Voice & Webhook Diagnostics: check BACKEND_URL reachability and sync clinic AI assistants to Vapi
"""
import re
import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.responses import APIResponse
from app.core.security import hash_password
from app.models.agent import Agent, AgentStatus, CallSession
from app.models.appointment import Appointment
from app.models.business import BusinessHours, BusinessProfile
from app.models.staff import Service, Staff
from app.models.tenant import (
    BusinessType, MemberRole, MemberStatus, SaasPlan, Tenant, TenantMembership,
    TenantSettings, TenantStatus, User,
)
from app.tenancy.context import SuperAdminUser
from app.voice.vapi.assistant_factory import AssistantFactory

router = APIRouter(prefix="/superadmin", tags=["superadmin"])


def _slugify(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return base or f"item-{uuid.uuid4().hex[:6]}"


# ── Schemas ───────────────────────────────────────────────────────────────────

class SuperClinicCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str | None = None
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    description: str | None = None
    timezone: str = "Asia/Kolkata"
    plan: str = "starter"
    enabled: bool = True
    owner_name: str = Field(min_length=2, max_length=255)
    owner_email: EmailStr
    owner_password: str = Field(min_length=8, max_length=128)


class SuperClinicUpdateIn(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    description: str | None = None
    plan: str | None = None
    enabled: bool | None = None


class SuperClinicStatusIn(BaseModel):
    enabled: bool


class SaasPlanCreateIn(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=100)
    description: str | None = None
    price_monthly: int = Field(default=0, ge=0)
    billing_cycle: str = "monthly"
    max_doctors: int = Field(default=2, ge=1)
    max_agents: int = Field(default=1, ge=1)
    max_monthly_calls: int = Field(default=300, ge=1)
    features: list[str] = []
    is_active: bool = True
    sort_order: int = 0


class SaasPlanUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    price_monthly: int | None = Field(default=None, ge=0)
    billing_cycle: str | None = None
    max_doctors: int | None = Field(default=None, ge=1)
    max_agents: int | None = Field(default=None, ge=1)
    max_monthly_calls: int | None = Field(default=None, ge=1)
    features: list[str] | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class OwnerStatusIn(BaseModel):
    is_active: bool


# ── Helpers ───────────────────────────────────────────────────────────────────

def _serialize_plan(p: SaasPlan, clinics_count: int = 0) -> dict:
    return {
        "id": str(p.id),
        "code": p.code,
        "name": p.name,
        "description": p.description,
        "price_monthly": p.price_monthly,
        "billing_cycle": p.billing_cycle,
        "max_doctors": p.max_doctors,
        "max_agents": p.max_agents,
        "max_monthly_calls": p.max_monthly_calls,
        "features": list(p.features or []),
        "is_active": p.is_active,
        "sort_order": p.sort_order,
        "clinics_count": clinics_count,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def _serialize_clinic(db: AsyncSession, t: Tenant, plans_by_code: dict[str, SaasPlan] | None = None) -> dict:
    prof = (
        await db.execute(select(BusinessProfile).where(BusinessProfile.tenant_id == t.id))
    ).scalar_one_or_none()
    doctors_count = (
        await db.execute(select(func.count(Staff.id)).where(Staff.tenant_id == t.id, Staff.is_active == True))
    ).scalar() or 0
    services_count = (
        await db.execute(select(func.count(Service.id)).where(Service.tenant_id == t.id, Service.is_active == True))
    ).scalar() or 0
    appts_count = (
        await db.execute(select(func.count(Appointment.id)).where(Appointment.tenant_id == t.id))
    ).scalar() or 0
    calls_count = (
        await db.execute(select(func.count(CallSession.id)).where(CallSession.tenant_id == t.id))
    ).scalar() or 0
    agent = (
        await db.execute(select(Agent).where(Agent.tenant_id == t.id).limit(1))
    ).scalar_one_or_none()

    owner_row = (
        await db.execute(
            select(User)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .where(
                TenantMembership.tenant_id == t.id,
                TenantMembership.role == MemberRole.owner,
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    plan_code = t.plan or "starter"
    plan_obj = plans_by_code.get(plan_code) if plans_by_code is not None else (
        await db.execute(select(SaasPlan).where(SaasPlan.code == plan_code))
    ).scalar_one_or_none()

    status_val = t.status.value if hasattr(t.status, "value") else str(t.status)
    return {
        "id": str(t.id),
        "name": prof.display_name if prof else t.name,
        "slug": t.slug,
        "plan": plan_code,
        "plan_name": plan_obj.name if plan_obj else plan_code.title(),
        "plan_price_monthly": plan_obj.price_monthly if plan_obj else 0,
        "status": status_val,
        "enabled": t.status == TenantStatus.active,
        "city": prof.city if prof else None,
        "address": prof.address if prof else None,
        "phone": prof.phone if prof else None,
        "description": prof.description if prof else None,
        "timezone": t.timezone,
        "owner_name": owner_row.full_name if owner_row else None,
        "owner_email": owner_row.email if owner_row else None,
        "doctors_count": doctors_count,
        "services_count": services_count,
        "appointments_count": appts_count,
        "calls_count": calls_count,
        "voice_ready": bool(agent and agent.status == AgentStatus.active and agent.provider_assistant_id),
        "assistant_id": agent.provider_assistant_id if agent else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


# ── Clinics Management ────────────────────────────────────────────────────────

@router.get("/clinics", response_model=APIResponse[list[dict]])
async def list_all_clinics(
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    plans = (await db.execute(select(SaasPlan))).scalars().all()
    plans_by_code = {p.code: p for p in plans}
    tenants = (await db.execute(select(Tenant).order_by(Tenant.created_at))).scalars().all()
    return APIResponse.ok([await _serialize_clinic(db, t, plans_by_code) for t in tenants])


@router.post("/clinics", response_model=APIResponse[dict])
async def create_clinic(
    body: SuperClinicCreateIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    email_clean = body.owner_email.strip().lower()
    if (await db.execute(select(User).where(User.email == email_clean))).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Owner email already exists")

    plan_code = body.plan.strip().lower()
    plan_obj = (await db.execute(select(SaasPlan).where(SaasPlan.code == plan_code))).scalar_one_or_none()
    if not plan_obj:
        raise HTTPException(status_code=400, detail=f"Unknown SaaS plan '{body.plan}'")

    base_slug = _slugify(body.slug or body.name)
    slug = base_slug
    if (await db.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none():
        slug = f"{base_slug}-{uuid.uuid4().hex[:4]}"

    tenant = Tenant(
        name=body.name.strip(),
        slug=slug,
        business_type=BusinessType.clinic,
        timezone=body.timezone,
        status=TenantStatus.active if body.enabled else TenantStatus.suspended,
        plan=plan_code,
    )
    db.add(tenant)
    await db.flush()

    db.add(TenantSettings(
        tenant_id=tenant.id,
        default_language="hi",
        booking_rules={"advance_booking_days": 30, "cancellation_hours": 2, "buffer_minutes": 5},
    ))
    db.add(BusinessProfile(
        tenant_id=tenant.id,
        display_name=body.name.strip(),
        city=body.city.strip() if body.city else None,
        address=body.address.strip() if body.address else None,
        phone=body.phone.strip() if body.phone else None,
        description=body.description.strip() if body.description else None,
    ))

    for wd in range(6):
        db.add(BusinessHours(tenant_id=tenant.id, weekday=wd, opens_at="10:00", closes_at="17:30", is_closed=False))
    db.add(BusinessHours(tenant_id=tenant.id, weekday=6, is_closed=True))

    owner_user = User(
        email=email_clean,
        password_hash=hash_password(body.owner_password),
        full_name=body.owner_name.strip(),
        is_superadmin=False,
    )
    db.add(owner_user)
    await db.flush()

    db.add(TenantMembership(
        tenant_id=tenant.id,
        user_id=owner_user.id,
        role=MemberRole.owner,
        status=MemberStatus.active,
    ))

    db.add(Agent(
        tenant_id=tenant.id,
        provider="vapi",
        name=f"{body.name.strip()} Receptionist",
        language="hi",
        status=AgentStatus.draft,
    ))

    await db.flush()
    return APIResponse.ok(await _serialize_clinic(db, tenant), "Clinic registered successfully")


@router.patch("/clinics/{tenant_id}", response_model=APIResponse[dict])
async def update_clinic(
    tenant_id: uuid.UUID,
    body: SuperClinicUpdateIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Clinic not found")

    if body.name is not None:
        tenant.name = body.name.strip()
    if body.plan is not None:
        plan_code = body.plan.strip().lower()
        plan_obj = (await db.execute(select(SaasPlan).where(SaasPlan.code == plan_code))).scalar_one_or_none()
        if not plan_obj:
            raise HTTPException(status_code=400, detail=f"Unknown SaaS plan '{body.plan}'")
        tenant.plan = plan_code
    if body.enabled is not None:
        tenant.status = TenantStatus.active if body.enabled else TenantStatus.suspended

    prof = (await db.execute(select(BusinessProfile).where(BusinessProfile.tenant_id == tenant.id))).scalar_one_or_none()
    if not prof:
        prof = BusinessProfile(tenant_id=tenant.id, display_name=tenant.name)
        db.add(prof)
    if body.name is not None:
        prof.display_name = body.name.strip()
    if body.city is not None:
        prof.city = body.city.strip() or None
    if body.address is not None:
        prof.address = body.address.strip() or None
    if body.phone is not None:
        prof.phone = body.phone.strip() or None
    if body.description is not None:
        prof.description = body.description.strip() or None

    await db.flush()
    return APIResponse.ok(await _serialize_clinic(db, tenant), "Clinic updated")


@router.patch("/clinics/{tenant_id}/status", response_model=APIResponse[dict])
async def toggle_clinic_status(
    tenant_id: uuid.UUID,
    body: SuperClinicStatusIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Clinic not found")
    tenant.status = TenantStatus.active if body.enabled else TenantStatus.suspended
    await db.flush()
    return APIResponse.ok(
        await _serialize_clinic(db, tenant),
        "Clinic activated on patient portal (/)" if body.enabled else "Clinic deactivated from patient portal (/)",
    )


@router.delete("/clinics/{tenant_id}", response_model=APIResponse[None])
async def delete_clinic(
    tenant_id: uuid.UUID,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Clinic not found")
    await db.execute(delete(Tenant).where(Tenant.id == tenant_id))
    await db.flush()
    return APIResponse.ok(None, "Clinic deleted")


# ── SaaS Plans Management ─────────────────────────────────────────────────────

@router.get("/plans", response_model=APIResponse[list[dict]])
async def list_plans(
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    plans = (
        await db.execute(select(SaasPlan).order_by(SaasPlan.sort_order, SaasPlan.price_monthly))
    ).scalars().all()

    counts_rows = (
        await db.execute(select(Tenant.plan, func.count(Tenant.id)).group_by(Tenant.plan))
    ).all()
    counts = {row[0]: row[1] for row in counts_rows}

    return APIResponse.ok([_serialize_plan(p, counts.get(p.code, 0)) for p in plans])


@router.post("/plans", response_model=APIResponse[dict])
async def create_plan(
    body: SaasPlanCreateIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    code = _slugify(body.code)
    existing = (await db.execute(select(SaasPlan).where(SaasPlan.code == code))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail=f"Plan code '{code}' already exists")

    plan = SaasPlan(
        code=code,
        name=body.name.strip(),
        description=body.description.strip() if body.description else None,
        price_monthly=body.price_monthly,
        billing_cycle=body.billing_cycle.strip() or "monthly",
        max_doctors=body.max_doctors,
        max_agents=body.max_agents,
        max_monthly_calls=body.max_monthly_calls,
        features=[f.strip() for f in body.features if f and f.strip()],
        is_active=body.is_active,
        sort_order=body.sort_order,
    )
    db.add(plan)
    await db.flush()
    await db.refresh(plan)
    return APIResponse.ok(_serialize_plan(plan, 0), "SaaS plan created")


@router.patch("/plans/{plan_id}", response_model=APIResponse[dict])
async def update_plan(
    plan_id: uuid.UUID,
    body: SaasPlanUpdateIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    plan = (await db.execute(select(SaasPlan).where(SaasPlan.id == plan_id))).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="SaaS plan not found")

    if body.name is not None:
        plan.name = body.name.strip()
    if body.description is not None:
        plan.description = body.description.strip() or None
    if body.price_monthly is not None:
        plan.price_monthly = body.price_monthly
    if body.billing_cycle is not None:
        plan.billing_cycle = body.billing_cycle.strip() or "monthly"
    if body.max_doctors is not None:
        plan.max_doctors = body.max_doctors
    if body.max_agents is not None:
        plan.max_agents = body.max_agents
    if body.max_monthly_calls is not None:
        plan.max_monthly_calls = body.max_monthly_calls
    if body.features is not None:
        plan.features = [f.strip() for f in body.features if f and f.strip()]
    if body.is_active is not None:
        plan.is_active = body.is_active
    if body.sort_order is not None:
        plan.sort_order = body.sort_order

    await db.flush()
    clinics_count = (
        await db.execute(select(func.count(Tenant.id)).where(Tenant.plan == plan.code))
    ).scalar() or 0
    return APIResponse.ok(_serialize_plan(plan, clinics_count), "SaaS plan updated")


@router.delete("/plans/{plan_id}", response_model=APIResponse[None])
async def delete_plan(
    plan_id: uuid.UUID,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    plan = (await db.execute(select(SaasPlan).where(SaasPlan.id == plan_id))).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="SaaS plan not found")

    in_use = (
        await db.execute(select(func.count(Tenant.id)).where(Tenant.plan == plan.code))
    ).scalar() or 0
    if in_use > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Plan '{plan.name}' is currently assigned to {in_use} clinic(s). Move those clinics to another plan before deleting.",
        )

    await db.execute(delete(SaasPlan).where(SaasPlan.id == plan_id))
    await db.flush()
    return APIResponse.ok(None, "SaaS plan deleted")


# ── Clinic Owners / Platform Users ────────────────────────────────────────────

@router.get("/owners", response_model=APIResponse[list[dict]])
async def list_clinic_owners(
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(User, TenantMembership, Tenant)
            .join(TenantMembership, TenantMembership.user_id == User.id)
            .join(Tenant, Tenant.id == TenantMembership.tenant_id)
            .where(User.is_superadmin == False)
            .order_by(User.created_at.desc())
        )
    ).all()

    return APIResponse.ok([
        {
            "id": str(u.id),
            "full_name": u.full_name,
            "email": u.email,
            "is_active": u.is_active,
            "role": m.role.value if hasattr(m.role, "value") else str(m.role),
            "clinic_id": str(t.id),
            "clinic_name": t.name,
            "clinic_plan": t.plan,
            "clinic_enabled": t.status == TenantStatus.active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u, m, t in rows
    ])


@router.patch("/owners/{user_id}/status", response_model=APIResponse[dict])
async def toggle_owner_status(
    user_id: uuid.UUID,
    body: OwnerStatusIn,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    user = (
        await db.execute(select(User).where(User.id == user_id, User.is_superadmin == False))
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Clinic owner not found")
    user.is_active = body.is_active
    await db.flush()
    return APIResponse.ok(
        {"id": str(user.id), "is_active": user.is_active},
        "Owner account activated" if user.is_active else "Owner account suspended",
    )


# ── Platform Voice & Webhook Diagnostics + Sync ───────────────────────────────

@router.get("/platform-status", response_model=APIResponse[dict])
async def get_platform_status(_admin: SuperAdminUser):
    backend_url = settings.BACKEND_URL.rstrip("/")
    webhook_url = f"{backend_url}/api/v1/voice/vapi/webhook"
    health_url = f"{backend_url}/health"

    reachable = False
    health_status: int | None = None
    health_error: str | None = None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            res = await client.get(health_url)
            health_status = res.status_code
            if res.status_code == 200 and "ok" in res.text.lower():
                reachable = True
            else:
                health_error = f"HTTP {res.status_code} at {health_url}"
    except Exception as exc:
        health_error = str(exc)

    return APIResponse.ok({
        "backend_url": backend_url,
        "webhook_url": webhook_url,
        "vapi_public_key_set": bool(settings.VAPI_PUBLIC_KEY),
        "vapi_private_key_set": bool(settings.VAPI_PRIVATE_API_KEY),
        "vapi_webhook_secret_set": bool(settings.VAPI_WEBHOOK_SECRET),
        "webhook_reachable": reachable,
        "health_status_code": health_status,
        "health_error": health_error,
    })


@router.post("/clinics/{tenant_id}/sync-voice", response_model=APIResponse[dict])
async def sync_clinic_voice(
    tenant_id: uuid.UUID,
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Clinic not found")

    agent = (await db.execute(select(Agent).where(Agent.tenant_id == tenant.id).limit(1))).scalar_one_or_none()
    if not agent:
        agent = Agent(
            tenant_id=tenant.id,
            provider="vapi",
            name=f"{tenant.name} Receptionist",
            language="hi",
            status=AgentStatus.draft,
        )
        db.add(agent)
        await db.flush()

    factory = AssistantFactory(db)
    version = await factory.publish_agent(tenant, agent, sync_remote=bool(settings.VAPI_PRIVATE_API_KEY))
    return APIResponse.ok({
        "tenant_id": str(tenant.id),
        "assistant_id": agent.provider_assistant_id,
        "version": version.version,
    }, f"AI Receptionist synced for {tenant.name}")


@router.post("/sync-all-voices", response_model=APIResponse[dict])
async def sync_all_voices(
    _admin: SuperAdminUser,
    db: AsyncSession = Depends(get_db),
):
    tenants = (
        await db.execute(select(Tenant).where(Tenant.status == TenantStatus.active))
    ).scalars().all()

    synced = 0
    failed: list[dict] = []
    factory = AssistantFactory(db)

    for tenant in tenants:
        agent = (
            await db.execute(
                select(Agent).where(Agent.tenant_id == tenant.id, Agent.status == AgentStatus.active).limit(1)
            )
        ).scalar_one_or_none()
        if not agent:
            continue
        try:
            await factory.publish_agent(tenant, agent, sync_remote=bool(settings.VAPI_PRIVATE_API_KEY))
            synced += 1
        except Exception as exc:
            failed.append({"clinic": tenant.name, "error": str(exc)})

    return APIResponse.ok(
        {"synced_count": synced, "failed": failed},
        f"Synced {synced} active clinic assistant(s) to Vapi",
    )
