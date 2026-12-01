"""
Multi-tenant context — strict tenant isolation for clinic users,
plus independent SuperAdminUser dependency.
"""
import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.exceptions import http_forbidden, http_unauthorized
from app.core.security import decode_token
from app.models.tenant import MemberRole, MemberStatus, TenantMembership, User


class TenantContext:
    """Injected into clinic routes requiring a resolved tenant."""
    def __init__(self, tenant, user: User, membership: TenantMembership):
        self.tenant = tenant
        self.user = user
        self.membership = membership
        self.tenant_id: uuid.UUID = tenant.id
        self.role: MemberRole = membership.role

    def require_role(self, *allowed: MemberRole):
        if self.role not in allowed:
            raise http_forbidden()


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Extract and validate JWT → return User."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise http_unauthorized()
    token = auth_header.split(" ", 1)[1]
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise http_unauthorized()
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise http_unauthorized()

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise http_unauthorized()
    return user


async def require_superadmin(
    user: User = Depends(get_current_user),
) -> User:
    if not user.is_superadmin:
        raise HTTPException(status_code=403, detail="Superadmin privileges required")
    return user


async def get_tenant_context(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    """Resolve clinic strictly from the user's own membership."""
    tenant_id_str = request.headers.get("X-Tenant-ID") or request.path_params.get("tenant_id")
    if not tenant_id_str:
        raise HTTPException(status_code=400, detail="Tenant ID required")

    try:
        tenant_id = uuid.UUID(tenant_id_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    result = await db.execute(
        select(TenantMembership)
        .where(
            TenantMembership.tenant_id == tenant_id,
            TenantMembership.user_id == user.id,
            TenantMembership.status == MemberStatus.active,
        )
        .options(selectinload(TenantMembership.tenant))
    )
    membership = result.scalar_one_or_none()
    if not membership:
        raise http_forbidden()

    return TenantContext(
        tenant=membership.tenant,
        user=user,
        membership=membership,
    )


CurrentUser = Annotated[User, Depends(get_current_user)]
SuperAdminUser = Annotated[User, Depends(require_superadmin)]
CurrentTenant = Annotated[TenantContext, Depends(get_tenant_context)]
