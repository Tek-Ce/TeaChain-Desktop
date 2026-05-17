"""Farmer model — one record per registered user."""
import uuid
from sqlalchemy import String, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Farmer(Base):
    __tablename__ = "farmers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)  # bcrypt hash of PIN
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    factories = relationship("Factory", back_populates="farmer", cascade="all, delete-orphan")
    fields = relationship("Field", back_populates="farmer", cascade="all, delete-orphan")
    deliveries = relationship("Delivery", back_populates="farmer", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="farmer", cascade="all, delete-orphan")
    inventory_items = relationship("Inventory", back_populates="farmer", cascade="all, delete-orphan")
    expenses = relationship("Expense", back_populates="farmer", cascade="all, delete-orphan")
    pruning_records = relationship("PruningRecord", back_populates="farmer", cascade="all, delete-orphan")
    deduction_templates = relationship("DeductionTemplate", back_populates="farmer", cascade="all, delete-orphan")
    sms_inbox = relationship("SmsInbox", back_populates="farmer", cascade="all, delete-orphan")
    forecast_cache = relationship("ForecastCache", back_populates="farmer", cascade="all, delete-orphan")
    advisory_log = relationship("AdvisoryLog", back_populates="farmer", cascade="all, delete-orphan")
    bonus_policies = relationship("FactoryBonusPolicy", back_populates="farmer", cascade="all, delete-orphan")
    bonus_payments = relationship("BonusPayment", back_populates="farmer", cascade="all, delete-orphan")
    labour_rates = relationship("LabourRate", back_populates="farmer", cascade="all, delete-orphan")
