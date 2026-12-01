"""
Tenant schemas.
"""
import uuid
from enum import Enum

from pydantic import BaseModel, Field


class BusinessTypeEnum(str, Enum):
    clinic = "clinic"
    salon = "salon"


class CreateTenantRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    business_type: BusinessTypeEnum = BusinessTypeEnum.clinic
    timezone: str = "Asia/Kolkata"


class UpdateTenantRequest(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=255)
    timezone: str | None = None


class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    business_type: str
    timezone: str
    status: str

    model_config = {"from_attributes": True}


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: str
    status: str

    model_config = {"from_attributes": True}


class InviteMemberRequest(BaseModel):
    user_id: uuid.UUID
    role: str = "receptionist"


class UpdateMemberRequest(BaseModel):
    role: str
