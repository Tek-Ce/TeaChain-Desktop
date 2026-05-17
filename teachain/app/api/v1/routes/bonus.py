"""Bonus routes — factory auction bonus management."""
from uuid import UUID
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.services.bonus_service import (
    list_policies, upsert_policy, delete_policy,
    record_bonus, list_bonuses, confirm_bonus, delete_bonus,
    get_bonus_summary, suggest_periods,
)

router = APIRouter()


# ── Schemas ───────────────────────────────────────────────────────────────────

class PolicyIn(BaseModel):
    factory_id: UUID
    frequency: str   # annual | semi_annual | quarterly
    notes: Optional[str] = None

class BonusIn(BaseModel):
    factory_id: UUID
    period_start: date
    period_end: date
    bonus_price_per_kg: float
    notes: Optional[str] = None


# ── Policy endpoints ──────────────────────────────────────────────────────────

@router.get("/policies")
async def get_policies(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await list_policies(db, farmer.id)
    return {"status": "success", "data": data, "message": "Bonus policies"}


@router.post("/policies")
async def set_policy(
    body: PolicyIn,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    if body.frequency not in ("annual", "semi_annual", "quarterly"):
        raise HTTPException(400, "frequency must be annual, semi_annual, or quarterly")
    policy = await upsert_policy(db, farmer.id, body.factory_id, body.frequency, body.notes)
    return {"status": "success", "data": {"id": str(policy.id), "frequency": policy.frequency},
            "message": "Policy saved"}


@router.delete("/policies/{policy_id}")
async def remove_policy(
    policy_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    ok = await delete_policy(db, farmer.id, policy_id)
    if not ok:
        raise HTTPException(404, "Policy not found")
    return {"status": "success", "message": "Policy removed"}


@router.get("/suggest-periods")
async def get_suggest_periods(
    factory_id: UUID = Query(...),
    year: int = Query(default=None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Return standard period options for a factory's bonus frequency."""
    from app.services.bonus_service import get_policy as _get_policy
    ref_year = year or date.today().year
    policy = await _get_policy(db, farmer.id, factory_id)
    frequency = policy.frequency if policy else "annual"
    periods = suggest_periods(frequency, ref_year)
    return {
        "status": "success",
        "data": {
            "frequency": frequency,
            "periods": [{"start": str(p["start"]), "end": str(p["end"]), "label": p["label"]}
                        for p in periods],
        },
        "message": f"{frequency} periods for {ref_year}",
    }


# ── Bonus payment endpoints ───────────────────────────────────────────────────

@router.get("/")
async def get_bonuses(
    factory_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await list_bonuses(db, farmer.id, factory_id, status)
    return {"status": "success", "data": data, "message": "Bonus payments"}


@router.post("/")
async def create_bonus(
    body: BonusIn,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    if body.period_end < body.period_start:
        raise HTTPException(400, "period_end must be >= period_start")
    if body.bonus_price_per_kg <= 0:
        raise HTTPException(400, "bonus_price_per_kg must be positive")
    data = await record_bonus(
        db, farmer.id, body.factory_id,
        body.period_start, body.period_end,
        body.bonus_price_per_kg, body.notes,
    )
    return {"status": "success", "data": data, "message": "Bonus recorded"}


@router.put("/{bonus_id}/confirm")
async def confirm_bonus_payment(
    bonus_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await confirm_bonus(db, farmer.id, bonus_id)
    if not data:
        raise HTTPException(404, "Bonus payment not found")
    return {"status": "success", "data": data, "message": "Bonus confirmed"}


@router.delete("/{bonus_id}")
async def delete_bonus_payment(
    bonus_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    ok = await delete_bonus(db, farmer.id, bonus_id)
    if not ok:
        raise HTTPException(404, "Bonus payment not found")
    return {"status": "success", "message": "Bonus deleted"}


@router.get("/summary")
async def bonus_summary(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await get_bonus_summary(db, farmer.id, start_date=start_date, end_date=end_date)
    return {"status": "success", "data": data, "message": "Bonus summary"}
