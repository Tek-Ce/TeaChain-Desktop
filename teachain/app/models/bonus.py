"""Factory bonus models.

FactoryBonusPolicy — per-factory bonus frequency setting (annual/semi_annual/quarterly).
BonusPayment       — one record per declared bonus event; total_bonus = total_kilos × bonus_price_per_kg.
"""
import uuid
from decimal import Decimal
from datetime import date, datetime
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Numeric, Date, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class FactoryBonusPolicy(Base):
    __tablename__ = "factory_bonus_policies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    factory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("factories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # annual | semi_annual | quarterly
    frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="annual")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="bonus_policies")
    factory = relationship("Factory", back_populates="bonus_policies")
    bonus_payments = relationship("BonusPayment", back_populates="policy")


class BonusPayment(Base):
    __tablename__ = "bonus_payments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    factory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("factories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("factory_bonus_policies.id", ondelete="SET NULL"), nullable=True
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    # KES per kg above the standard price — declared by factory
    bonus_price_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    # Sum of delivery kilos for this factory in the period (auto-computed)
    total_kilos: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # total_kilos × bonus_price_per_kg
    total_bonus: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # pending | confirmed
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="bonus_payments")
    factory = relationship("Factory", back_populates="bonus_payments")
    policy = relationship("FactoryBonusPolicy", back_populates="bonus_payments")
