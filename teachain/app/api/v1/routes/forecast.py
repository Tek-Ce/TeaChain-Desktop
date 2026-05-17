"""Forecast routes — harvest and income prediction."""
from uuid import UUID
from datetime import date
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.services.forecast_service import harvest_forecast, income_forecast
from app.services.integrated_yield_model import backtest as integrated_backtest

router = APIRouter()


@router.get("/harvest")
async def forecast_harvest(
    field_id: UUID = Query(...),
    quarter: date = Query(..., description="First day of the quarter"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await harvest_forecast(db, farmer.id, field_id, quarter)
    if "error" in result:
        return {"status": "error", "data": result, "message": result["error"]}
    return {"status": "success", "data": result, "message": "Harvest forecast computed"}


@router.get("/income")
async def forecast_income(
    quarter: date = Query(..., description="First day of the quarter"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await income_forecast(db, farmer.id, quarter)
    return {"status": "success", "data": result, "message": "Income forecast computed"}


@router.get("/backtest")
async def forecast_backtest(
    field_id: UUID = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Run integrated model backtest — returns MAPE, RMSE, R²."""
    try:
        result = await integrated_backtest(db, field_id)
        if "error" in result:
            return {"status": "error", "data": result, "message": result["error"]}
        return {"status": "success", "data": result, "message": "Backtest complete"}
    except Exception as e:
        return {"status": "error", "data": {"error": str(e)}, "message": str(e)}
