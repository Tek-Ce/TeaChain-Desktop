"""Pruning routes — record pruning, recovery analysis, seasonal stats."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.pruning import PruningRecord
from app.services.pruning_service import record_pruning, get_recovery_curve
from app.services.pruning_phase_service import update_field_phase

router = APIRouter()


class PruningCreate(BaseModel):
    field_id: UUID
    date: date
    cost: Optional[Decimal] = None
    notes: Optional[str] = None
    prune_start_date: Optional[date] = None
    prune_end_date: Optional[date] = None


class PruningUpdate(BaseModel):
    cost: Optional[Decimal] = None
    notes: Optional[str] = None
    prune_start_date: Optional[date] = None
    prune_end_date: Optional[date] = None


def _serialize(p: PruningRecord) -> dict:
    return {
        "id": str(p.id),
        "field_id": str(p.field_id),
        "date": str(p.date),
        "prune_start_date": str(p.prune_start_date) if p.prune_start_date else None,
        "prune_end_date": str(p.prune_end_date) if p.prune_end_date else None,
        "cost": float(p.cost) if p.cost is not None else None,
        "notes": p.notes,
        "is_active": p.is_active,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


@router.post("/", status_code=201)
async def create_pruning(
    body: PruningCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    pruning = await record_pruning(
        db, farmer.id, body.field_id, body.date, body.cost, body.notes,
        prune_start_date=body.prune_start_date,
        prune_end_date=body.prune_end_date,
    )
    # Update phase immediately
    await update_field_phase(db, body.field_id)
    return {"status": "success", "data": _serialize(pruning), "message": "Pruning recorded"}


@router.get("/seasonal")
async def seasonal_pruning(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PruningRecord).where(
            PruningRecord.farmer_id == farmer.id,
            PruningRecord.is_active == True,
        )
    )
    records = result.scalars().all()
    monthly: dict[int, list] = {}
    for r in records:
        monthly.setdefault(r.date.month, []).append(r.date)
    data = [{"month": m, "count": len(monthly[m])} for m in sorted(monthly)]
    return {"status": "success", "data": data, "message": "Seasonal pruning stats"}


@router.get("/")
async def list_pruning(
    field_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(PruningRecord).where(
        PruningRecord.farmer_id == farmer.id,
        PruningRecord.is_active == True,
    )
    if field_id:
        stmt = stmt.where(PruningRecord.field_id == field_id)
    result = await db.execute(stmt.order_by(PruningRecord.date.desc()))
    records = result.scalars().all()
    return {
        "status": "success",
        "data": [_serialize(r) for r in records],
        "message": f"{len(records)} pruning records",
    }


@router.get("/{pruning_id}/recovery")
async def pruning_recovery(
    pruning_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PruningRecord).where(
            PruningRecord.id == pruning_id,
            PruningRecord.farmer_id == farmer.id,
            PruningRecord.is_active == True,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Pruning record not found")
    data = await get_recovery_curve(db, pruning_id)
    return {"status": "success", "data": data, "message": "Recovery curve computed"}


@router.get("/{pruning_id}")
async def get_pruning(
    pruning_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PruningRecord).where(
            PruningRecord.id == pruning_id,
            PruningRecord.farmer_id == farmer.id,
            PruningRecord.is_active == True,
        )
    )
    pruning = result.scalar_one_or_none()
    if not pruning:
        raise HTTPException(status_code=404, detail="Pruning record not found")
    return {"status": "success", "data": _serialize(pruning), "message": "OK"}


@router.put("/{pruning_id}")
async def update_pruning(
    pruning_id: UUID,
    body: PruningUpdate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PruningRecord).where(
            PruningRecord.id == pruning_id,
            PruningRecord.farmer_id == farmer.id,
            PruningRecord.is_active == True,
        )
    )
    pruning = result.scalar_one_or_none()
    if not pruning:
        raise HTTPException(status_code=404, detail="Pruning record not found")
    if body.cost is not None:
        pruning.cost = body.cost
    pruning.notes = body.notes
    if body.prune_start_date:
        pruning.prune_start_date = body.prune_start_date
    if body.prune_end_date:
        pruning.prune_end_date = body.prune_end_date
    await db.commit()
    await db.refresh(pruning)
    await update_field_phase(db, pruning.field_id)
    return {"status": "success", "data": _serialize(pruning), "message": "Pruning updated"}


@router.delete("/{pruning_id}")
async def delete_pruning(
    pruning_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PruningRecord).where(
            PruningRecord.id == pruning_id,
            PruningRecord.farmer_id == farmer.id,
            PruningRecord.is_active == True,
        )
    )
    pruning = result.scalar_one_or_none()
    if not pruning:
        raise HTTPException(status_code=404, detail="Pruning record not found")
    pruning.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Pruning record deleted"}
