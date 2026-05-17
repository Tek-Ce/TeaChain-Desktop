"""Delivery schemas."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class DeliveryCreate(BaseModel):
    factory_id: UUID
    date: date
    total_kilos: Decimal
    field_id: UUID | None = None  # if provided, auto-allocate full amount to this field


class AllocationItem(BaseModel):
    field_id: UUID
    kilos: Decimal


class AllocateRequest(BaseModel):
    allocations: list[AllocationItem]
