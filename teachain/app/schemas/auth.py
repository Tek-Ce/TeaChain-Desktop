"""Auth request/response schemas."""
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class FarmerCreate(BaseModel):
    name: str
    phone: str
    location: str | None = None


class FarmerResponse(BaseModel):
    id: UUID
    name: str
    phone: str
    location: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class OTPRequest(BaseModel):
    phone: str


class OTPVerify(BaseModel):
    phone: str
    otp: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    farmer: FarmerResponse
