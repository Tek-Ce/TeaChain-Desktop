"""ForecastCache and AdvisoryLog models."""
import uuid
from decimal import Decimal
from datetime import date, datetime
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Numeric, Date, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class ForecastCache(Base):
    __tablename__ = "forecast_cache"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fields.id", ondelete="CASCADE"), nullable=True, index=True)
    forecast_type: Mapped[str] = mapped_column(String(50), nullable=False)  # harvest/income/activity_roi
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    confidence_lower: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    confidence_upper: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False, default="stl_v1")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    farmer = relationship("Farmer", back_populates="forecast_cache")
    field = relationship("Field", back_populates="forecast_cache")


class AdvisoryLog(Base):
    __tablename__ = "advisory_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fields.id", ondelete="CASCADE"), nullable=True, index=True)
    advisory_type: Mapped[str] = mapped_column(String(50), nullable=False)  # fertilizer_window/prune_window
    message: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date] = mapped_column(Date, nullable=False)
    was_followed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    farmer = relationship("Farmer", back_populates="advisory_log")
    field = relationship("Field", back_populates="advisory_log")
