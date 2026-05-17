"""Expense schemas."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel


class ExpenseCreate(BaseModel):
    category: str  # wages/pruning/fertilizer/other
    subcategory: Optional[str] = None
    amount: Decimal
    description: Optional[str] = None
    field_id: Optional[UUID] = None
    date: date
