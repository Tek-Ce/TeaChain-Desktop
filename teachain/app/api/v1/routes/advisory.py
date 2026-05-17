"""Advisory routes — fertilizer and pruning timing recommendations."""
from uuid import UUID
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.forecast import AdvisoryLog
from app.services.advisory_service import generate_fertilizer_advisory, generate_pruning_advisory

router = APIRouter()


class FeedbackBody(BaseModel):
    was_followed: bool


@router.get("/fertilizer")
async def fertilizer_advisory(
    field_id: UUID = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await generate_fertilizer_advisory(db, farmer.id, field_id)
    if "error" in result:
        return {"status": "error", "data": result, "message": result["error"]}
    return {"status": "success", "data": result, "message": "Advisory generated"}


@router.get("/pruning")
async def pruning_advisory(
    field_id: UUID = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await generate_pruning_advisory(db, farmer.id, field_id)
    if "error" in result:
        return {"status": "error", "data": result, "message": result["error"]}
    return {"status": "success", "data": result, "message": "Advisory generated"}


@router.get("/active")
async def active_advisories(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    today = date.today()
    result = await db.execute(
        select(AdvisoryLog).where(
            AdvisoryLog.farmer_id == farmer.id,
            AdvisoryLog.valid_from <= today,
            AdvisoryLog.valid_until >= today,
        ).order_by(AdvisoryLog.computed_at.desc())
    )
    advisories = result.scalars().all()
    data = [
        {
            "id": str(a.id),
            "field_id": str(a.field_id) if a.field_id else None,
            "advisory_type": a.advisory_type,
            "message": a.message,
            "confidence": float(a.confidence),
            "valid_from": str(a.valid_from),
            "valid_until": str(a.valid_until),
            "was_followed": a.was_followed,
        }
        for a in advisories
    ]
    return {"status": "success", "data": data, "message": f"{len(data)} active advisories"}


@router.post("/{advisory_id}/feedback")
async def advisory_feedback(
    advisory_id: UUID,
    body: FeedbackBody,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AdvisoryLog).where(
            AdvisoryLog.id == advisory_id,
            AdvisoryLog.farmer_id == farmer.id,
        )
    )
    advisory = result.scalar_one_or_none()
    if not advisory:
        raise HTTPException(status_code=404, detail="Advisory not found")
    advisory.was_followed = body.was_followed
    await db.commit()
    return {"status": "success", "data": None, "message": "Feedback recorded"}
