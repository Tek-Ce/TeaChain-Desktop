"""Inventory schemas."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel


class InventoryCreate(BaseModel):
    item_type: str = "other"            # fertilizer/chemical/seed/tool
    item_name: str
    quantity: Decimal
    unit: str
    cost: Decimal
    purchase_date: date
    # Optional — auto-filled by lookup if item_type=fertilizer
    fertilizer_formulation: Optional[str] = None
    nutrient_n_pct: Optional[Decimal] = None
    nutrient_p_pct: Optional[Decimal] = None
    nutrient_k_pct: Optional[Decimal] = None
    nutrient_s_pct: Optional[Decimal] = None


class AllocateInventoryRequest(BaseModel):
    field_id: UUID
    quantity: Decimal
    date: date


class AdjustStockRequest(BaseModel):
    amount: Decimal  # positive to add, negative to remove
