"""Field model — individual tea field (plot) owned by a farmer."""
import uuid
from decimal import Decimal
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Field(Base):
    __tablename__ = "fields"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    acreage: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False)  # active/pruned/resting/retired
    pruning_phase: Mapped[str | None] = mapped_column(String(20), default="mature", nullable=True)
    last_phase_update: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_rented: Mapped[bool] = mapped_column(Boolean, default=False, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="fields")
    delivery_allocations = relationship("DeliveryAllocation", back_populates="field")
    input_allocations = relationship("InputAllocation", back_populates="field")
    expenses = relationship("Expense", back_populates="field")
    pruning_records = relationship("PruningRecord", back_populates="field")
    forecast_cache = relationship("ForecastCache", back_populates="field")
    advisory_log = relationship("AdvisoryLog", back_populates="field")
