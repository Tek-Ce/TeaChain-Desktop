"""Factory model — tea buying factory linked to a farmer."""
import uuid
from sqlalchemy import String, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Factory(Base):
    __tablename__ = "factories"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sms_sender_number: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="factories")
    deliveries = relationship("Delivery", back_populates="factory")
    payments = relationship("Payment", back_populates="factory")
    deduction_templates = relationship("DeductionTemplate", back_populates="factory", cascade="all, delete-orphan")
    bonus_policies = relationship("FactoryBonusPolicy", back_populates="factory", cascade="all, delete-orphan")
    bonus_payments = relationship("BonusPayment", back_populates="factory", cascade="all, delete-orphan")
