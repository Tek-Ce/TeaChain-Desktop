"""WeatherData model — daily weather per region."""
import uuid
from decimal import Decimal
from datetime import date
from sqlalchemy import String, DateTime, Numeric, Date, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class WeatherData(Base):
    __tablename__ = "weather_data"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    region: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    rainfall_mm: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    temp_min: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    temp_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    humidity: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="mock")  # mock | openweather
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
