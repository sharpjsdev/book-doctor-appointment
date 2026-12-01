"""
Customers API schemas — Phase 2 addition.
"""
import uuid
from pydantic import BaseModel


class CustomerOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    full_name: str
    phone: str | None
    email: str | None
    notes: str | None
    model_config = {"from_attributes": True}
