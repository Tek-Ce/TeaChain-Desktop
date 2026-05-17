"""LabourRate model — annual KES per KG rate paid to tea pluckers."""
import uuid
from decimal import Decimal
from datetime import datetime
from sqlalchemy import Integer, Boolean, DateTime, ForeignKey, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class LabourRate(Base):
    __tablename__ = "labour_rates"
    __table_args__ = (
        UniqueConstraint("farmer_id", "effective_year", name="uq_labour_rate_farmer_year"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    farmer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("farmers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    effective_year: Mapped[int] = mapped_column(Integer, nullable=False)
    rate_kes_per_kg: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now(), nullable=True)

    farmer = relationship("Farmer", back_populates="labour_rates")
