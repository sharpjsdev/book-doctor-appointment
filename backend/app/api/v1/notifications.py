"""
Notifications & Integrations routes (Email only — WhatsApp removed).
"""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.integration import IntegrationStatus, Notification, TenantIntegration
from app.models.tenant import MemberRole
from app.services.notification_service import NotificationService
from app.tenancy.context import CurrentTenant

router = APIRouter(tags=["notifications"])


class TestNotificationIn(BaseModel):
    recipient: EmailStr
    message: str = "Test notification from AppointmentAI Clinic"


class NotificationOut(BaseModel):
    id: uuid.UUID
    appointment_id: uuid.UUID | None
    channel: str
    recipient: str
    status: str
    message_body: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class EmailIntegrationIn(BaseModel):
    provider: str = "smtp"
    from_email: EmailStr
    api_key: str | None = None


class IntegrationOut(BaseModel):
    id: uuid.UUID
    provider: str
    integration_type: str
    status: str
    model_config = {"from_attributes": True}


@router.get("/notifications", response_model=APIResponse[list[NotificationOut]])
async def list_notifications(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Notification)
        .where(Notification.tenant_id == ctx.tenant_id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    )
    return APIResponse.ok([NotificationOut.model_validate(n) for n in res.scalars().all()])


@router.post("/notifications/test", response_model=APIResponse[NotificationOut])
async def send_test_notification(
    body: TestNotificationIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    svc = NotificationService(db)
    notif = await svc.send_email(
        tenant_id=ctx.tenant_id,
        recipient=body.recipient,
        message_body=body.message,
    )
    return APIResponse.ok(NotificationOut.model_validate(notif), "Test email notification queued")


@router.get("/integrations", response_model=APIResponse[list[IntegrationOut]])
async def list_integrations(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(TenantIntegration).where(TenantIntegration.tenant_id == ctx.tenant_id)
    )
    return APIResponse.ok([IntegrationOut.model_validate(i) for i in res.scalars().all()])


@router.post("/integrations/email", response_model=APIResponse[IntegrationOut])
async def configure_email_integration(
    body: EmailIntegrationIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    res = await db.execute(
        select(TenantIntegration).where(
            TenantIntegration.tenant_id == ctx.tenant_id,
            TenantIntegration.integration_type == "email",
        )
    )
    integ = res.scalar_one_or_none()
    creds = {"from_email": body.from_email, "configured": True}
    if integ:
        integ.provider = body.provider
        integ.encrypted_credentials = creds
        integ.status = IntegrationStatus.active
    else:
        integ = TenantIntegration(
            tenant_id=ctx.tenant_id,
            provider=body.provider,
            integration_type="email",
            encrypted_credentials=creds,
            status=IntegrationStatus.active,
        )
        db.add(integ)
    await db.flush()
    await db.refresh(integ)
    return APIResponse.ok(IntegrationOut.model_validate(integ), "Email integration saved")
