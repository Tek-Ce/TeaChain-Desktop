"""Weather routes — current conditions, rainfall/yield correlation, overlay chart."""
from uuid import UUID
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.weather import WeatherData
from app.services.weather_service import seed_mock_weather, get_correlation, get_overlay

router = APIRouter()

DEFAULT_REGION = "nandi_highlands"


def _farmer_region(farmer: Farmer) -> str:
    return farmer.location or DEFAULT_REGION


@router.get("/current")
async def current_weather(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    region = _farmer_region(farmer)

    # Seed if empty
    count_res = await db.execute(
        select(func.count(WeatherData.id)).where(WeatherData.region == region)
    )
    count = count_res.scalar() or 0
    if count < 30:
        await seed_mock_weather(db, region, years=5)

    result = await db.execute(
        select(WeatherData)
        .where(WeatherData.region == region)
        .order_by(WeatherData.date.desc())
        .limit(1)
    )
    latest = result.scalar_one_or_none()
    if not latest:
        return {"status": "error", "data": None, "message": "No weather data available"}

    return {
        "status": "success",
        "data": {
            "region": region,
            "date": str(latest.date),
            "rainfall_mm": float(latest.rainfall_mm) if latest.rainfall_mm else None,
            "temp_min": float(latest.temp_min) if latest.temp_min else None,
            "temp_max": float(latest.temp_max) if latest.temp_max else None,
            "source": latest.source,
        },
        "message": "OK",
    }


@router.get("/correlation")
async def rainfall_correlation(
    field_id: Optional[UUID] = Query(None),
    months: int = Query(12),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    region = _farmer_region(farmer)
    # Seed if empty
    count_res = await db.execute(
        select(func.count(WeatherData.id)).where(WeatherData.region == region)
    )
    if (count_res.scalar() or 0) < 30:
        await seed_mock_weather(db, region)

    result = await get_correlation(db, farmer.id, field_id, months, region)
    if "error" in result:
        return {"status": "error", "data": result, "message": result["error"]}
    return {"status": "success", "data": result, "message": "Correlation computed"}


@router.get("/overlay")
async def rainfall_overlay(
    months: int = Query(12),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    region = _farmer_region(farmer)
    count_res = await db.execute(
        select(func.count(WeatherData.id)).where(WeatherData.region == region)
    )
    if (count_res.scalar() or 0) < 30:
        await seed_mock_weather(db, region)

    data = await get_overlay(db, farmer.id, months, region)
    return {"status": "success", "data": data, "message": "OK"}
