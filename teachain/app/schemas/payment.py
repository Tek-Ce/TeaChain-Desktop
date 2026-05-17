"""Payment schemas."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class DeductionCreate(BaseModel):
    name: str
    amount: Decimal
    is_fixed: bool = False


class DeductionUpdate(BaseModel):
    amount: Decimal


class PaymentCreate(BaseModel):
    factory_id: UUID
    month: date  # first day of the month
    gross_pay: Decimal
    net_pay: Decimal
    status: str = "pending"  # pending or confirmed
    deductions: list[DeductionCreate] = []
