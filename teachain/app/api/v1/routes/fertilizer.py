"""Fertilizer routes — yield impact analysis."""
from uuid import UUID
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.services.fertilizer_service import get_impact, get_seasonal_impact, get_type_comparison

router = APIRouter()


@router.get("/impact/{field_id}")
async def fertilizer_impact(
    field_id: UUID,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await get_impact(db, farmer.id, field_id, start_date, end_date)
    return {"status": "success", "data": data, "message": f"{len(data)} fertilizer application impacts"}


@router.get("/type-comparison")
async def type_comparison(
    field_id: UUID = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await get_type_comparison(db, farmer.id, field_id)
    return {"status": "success", "data": data, "message": f"{len(data)} fertilizer types compared"}


@router.get("/seasonal")
async def seasonal_fertilizer(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await get_seasonal_impact(db, farmer.id)
    return {"status": "success", "data": data, "message": "Seasonal fertilizer impact by type"}
