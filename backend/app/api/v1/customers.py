"""
Customer management routes — tenant-isolated.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.responses import APIResponse
from app.models.appointment import Customer
from app.schemas.appointment import CustomerOut
from app.tenancy.context import CurrentTenant

router = APIRouter(prefix="/customers", tags=["customers"])


class CustomerUpdateIn(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None


@router.get("", response_model=APIResponse[list[CustomerOut]])
async def list_customers(
    ctx: CurrentTenant,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    q = select(Customer).where(Customer.tenant_id == ctx.tenant_id)
    if search:
        q = q.where(
            Customer.full_name.ilike(f"%{search}%") | Customer.phone.ilike(f"%{search}%")
        )
    res = await db.execute(q.order_by(Customer.created_at.desc()))
    return APIResponse.ok([CustomerOut.model_validate(c) for c in res.scalars().all()])


@router.get("/{customer_id}", response_model=APIResponse[CustomerOut])
async def get_customer(
    customer_id: uuid.UUID,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == ctx.tenant_id)
    )
    customer = res.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return APIResponse.ok(CustomerOut.model_validate(customer))


@router.patch("/{customer_id}", response_model=APIResponse[CustomerOut])
async def update_customer(
    customer_id: uuid.UUID,
    body: CustomerUpdateIn,
    ctx: CurrentTenant,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == ctx.tenant_id)
    )
    customer = res.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(customer, k, v)
    await db.flush()
    await db.refresh(customer)
    return APIResponse.ok(CustomerOut.model_validate(customer))
