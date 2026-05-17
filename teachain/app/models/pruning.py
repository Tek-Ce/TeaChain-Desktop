"""PruningRecord model — records pruning events per field."""
import uuid
from decimal import Decimal
from datetime import date
from sqlalchemy import String, Boolean, DateTime, ForeignKey, Numeric, Date, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class PruningRecord(Base):
    __tablename__ = "pruning_records"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True)
    field_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fields.id", ondelete="CASCADE"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    prune_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    prune_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="pruning_records")
    field = relationship("Field", back_populates="pruning_records")
