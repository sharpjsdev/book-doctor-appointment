"""
Services CRUD routes.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.staff import Service, ServiceCategory
from app.models.tenant import MemberRole
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/services", tags=["services"])


class ServiceIn(BaseModel):
    name: str
    description: str | None = None
    price: float | None = None
    duration_minutes: int = 30
    buffer_minutes: int = 0
    category: ServiceCategory = ServiceCategory.consultation
    is_active: bool = True


class ServiceOut(ServiceIn):
    id: uuid.UUID
    tenant_id: uuid.UUID
    model_config = {"from_attributes": True}


@router.get("", response_model=APIResponse[list[ServiceOut]])
async def list_services(ctx: CurrentTenant, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Service).where(Service.tenant_id == ctx.tenant_id, Service.is_active == True)
    )
    return APIResponse.ok([ServiceOut.model_validate(s) for s in result.scalars().all()])


@router.post("", response_model=APIResponse[ServiceOut])
async def create_service(
    body: ServiceIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    service = Service(tenant_id=ctx.tenant_id, **body.model_dump())
    db.add(service)
    await db.flush()
    await db.refresh(service)
    return APIResponse.ok(ServiceOut.model_validate(service), "Service created")


@router.patch("/{service_id}", response_model=APIResponse[ServiceOut])
async def update_service(
    service_id: uuid.UUID,
    body: ServiceIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(Service).where(Service.id == service_id, Service.tenant_id == ctx.tenant_id)
    )
    service = result.scalar_one_or_none()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(service, k, v)
    await db.flush()
    await db.refresh(service)
    return APIResponse.ok(ServiceOut.model_validate(service))


@router.delete("/{service_id}", response_model=APIResponse[None])
async def delete_service(
    service_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    ctx.require_role(MemberRole.owner, MemberRole.manager)
    result = await db.execute(
        select(Service).where(Service.id == service_id, Service.tenant_id == ctx.tenant_id)
    )
    service = result.scalar_one_or_none()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    service.is_active = False   # soft delete
    return APIResponse.ok(None, "Service deactivated")
