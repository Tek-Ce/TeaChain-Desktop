"""Factory schemas."""
from uuid import UUID
from pydantic import BaseModel


class FactoryCreate(BaseModel):
    name: str
    sms_sender_number: str
    location: str | None = None


class FactoryResponse(BaseModel):
    id: UUID
    name: str
    sms_sender_number: str
    location: str | None

    model_config = {"from_attributes": True}
