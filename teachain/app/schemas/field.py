"""Field schemas."""
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel


class FieldCreate(BaseModel):
    name: str
    acreage: Decimal
    location: str | None = None
    status: str = "active"
    is_rented: bool = False


class FieldResponse(BaseModel):
    id: UUID
    name: str
    acreage: Decimal
    location: str | None
    status: str
    is_rented: bool = False

    model_config = {"from_attributes": True}
