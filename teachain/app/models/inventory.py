"""Inventory and InputAllocation models."""
import uuid
from decimal import Decimal
from datetime import date
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Numeric, Date, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Inventory(Base):
    __tablename__ = "inventory"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    item_type: Mapped[str] = mapped_column(String(100), nullable=False)  # fertilizer/chemical/seed/tool
    item_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    remaining_qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit: Mapped[str] = mapped_column(String(50), nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # Fertilizer nutrient profile (migration 3)
    fertilizer_formulation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    nutrient_n_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    nutrient_p_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    nutrient_k_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    nutrient_s_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="inventory_items")
    allocations = relationship("InputAllocation", back_populates="inventory", cascade="all, delete-orphan")


class InputAllocation(Base):
    __tablename__ = "input_allocations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    inventory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fields.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    cost_attributed: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False)  # fertilizer/chemical/other
    # Nutrient tracking (migration 3)
    n_applied_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    n_per_acre: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    rainfall_7d_after: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    inventory = relationship("Inventory", back_populates="allocations")
    field = relationship("Field", back_populates="input_allocations")
