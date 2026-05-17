"""Weather service — mock weather data and rainfall/yield correlation."""
import random
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.field import Field
from app.models.weather import WeatherData
from app.models.delivery import Delivery, DeliveryAllocation

MONTHLY_RAINFALL = {
    1: 50, 2: 60, 3: 120, 4: 250, 5: 200,
    6: 40, 7: 20, 8: 25, 9: 30, 10: 80,
    11: 180, 12: 100,
}


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - date(year, month, 1)).days


async def seed_mock_weather(db: AsyncSession, region: str, years: int = 5) -> int:
    """Seed mock weather data for a region. Only if fewer than 30 records exist."""
    count_res = await db.execute(
        select(func.count(WeatherData.id)).where(WeatherData.region == region)
    )
    count = count_res.scalar() or 0
    if count >= 30:
        return 0

    today = date.today()
    start_date = date(today.year - years, 1, 1)
    seeded = 0

    current = start_date
    while current <= today:
        dim = _days_in_month(current.year, current.month)
        monthly_base = MONTHLY_RAINFALL[current.month]
        daily_rainfall = monthly_base * random.uniform(0.5, 1.5) / dim
        temp_min = 12 + random.uniform(-2, 2)
        temp_max = 24 + random.uniform(-2, 2)

        db.add(WeatherData(
            region=region,
            date=current,
            rainfall_mm=Decimal(str(round(daily_rainfall, 2))),
            temp_min=Decimal(str(round(temp_min, 1))),
            temp_max=Decimal(str(round(temp_max, 1))),
            source="mock",
        ))
        seeded += 1
        current += timedelta(days=1)

    await db.commit()
    return seeded


async def get_correlation(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: Optional[UUID],
    months: int = 12,
    region: str = "nandi_highlands",
) -> dict:
    try:
        from scipy import stats
    except ImportError:
        return {"error": "scipy not available"}

    # Monthly rainfall
    today = date.today()
    start_date = date(today.year if today.month > months % 12 else today.year - 1,
                      (today.month - months) % 12 + 1 if months < today.month else today.month - months + 12 * (months >= today.month),
                      1)

    # Simpler: go back `months` months
    start_year = today.year
    start_month = today.month - months
    while start_month <= 0:
        start_month += 12
        start_year -= 1
    start_date = date(start_year, start_month, 1)

    rainfall_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), WeatherData.date).label("month"),
            func.sum(WeatherData.rainfall_mm).label("rainfall_mm"),
        )
        .where(
            WeatherData.region == region,
            WeatherData.date >= start_date,
        )
        .group_by(text("1"))
        .order_by(text("1"))
    )
    rainfall_rows = rainfall_res.all()

    # Monthly kg
    if field_id:
        kg_res = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("month"),
                func.sum(DeliveryAllocation.kilos).label("kg"),
            )
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                DeliveryAllocation.field_id == field_id,
                Delivery.is_active == True,
                Delivery.date >= start_date,
                Delivery.farmer_id == farmer_id,
            )
            .group_by(text("1"))
            .order_by(text("1"))
        )
    else:
        kg_res = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("month"),
                func.sum(Delivery.total_kilos).label("kg"),
            )
            .where(
                Delivery.farmer_id == farmer_id,
                Delivery.is_active == True,
                Delivery.date >= start_date,
            )
            .group_by(text("1"))
            .order_by(text("1"))
        )
    kg_rows = kg_res.all()

    # Join by month
    rainfall_map = {str(r.month)[:7]: float(r.rainfall_mm) for r in rainfall_rows}
    kg_map = {str(r.month)[:7]: float(r.kg) for r in kg_rows}

    common_months = sorted(set(rainfall_map) & set(kg_map))
    if len(common_months) < 3:
        return {"error": "Insufficient overlapping data", "months_available": len(common_months)}

    rain_vals = [rainfall_map[m] for m in common_months]
    kg_vals = [kg_map[m] for m in common_months]

    corr, p_value = stats.pearsonr(rain_vals, kg_vals)

    monthly_data = [
        {"month": m, "rainfall_mm": rainfall_map[m], "kg": kg_map[m]}
        for m in common_months
    ]

    return {
        "correlation_coefficient": round(corr, 4),
        "p_value": round(p_value, 6),
        "monthly_data": monthly_data,
    }


async def get_overlay(
    db: AsyncSession,
    farmer_id: UUID,
    months: int = 12,
    region: str = "nandi_highlands",
) -> list[dict]:
    today = date.today()
    start_year = today.year
    start_month = today.month - months
    while start_month <= 0:
        start_month += 12
        start_year -= 1
    start_date = date(start_year, start_month, 1)

    rainfall_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), WeatherData.date).label("month"),
            func.sum(WeatherData.rainfall_mm).label("rainfall_mm"),
        )
        .where(WeatherData.region == region, WeatherData.date >= start_date)
        .group_by(text("1"))
        .order_by(text("1"))
    )
    rainfall_map = {str(r.month)[:7]: float(r.rainfall_mm) for r in rainfall_res}

    kg_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("month"),
            func.sum(Delivery.total_kilos).label("kg"),
        )
        .where(
            Delivery.farmer_id == farmer_id,
            Delivery.is_active == True,
            Delivery.date >= start_date,
        )
        .group_by(text("1"))
        .order_by(text("1"))
    )
    kg_map = {str(r.month)[:7]: float(r.kg) for r in kg_res}

    all_months = sorted(set(rainfall_map) | set(kg_map))
    return [
        {
            "month": m,
            "rainfall_mm": rainfall_map.get(m, 0.0),
            "total_kg": kg_map.get(m, 0.0),
        }
        for m in all_months
    ]
