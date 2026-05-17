"""Deduction template routes."""
from uuid import UUID
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.models.payment import DeductionTemplate

router = APIRouter()


class TemplateCreate(BaseModel):
    factory_id: UUID
    name: str
    default_amount: Decimal
    is_fixed: bool = False


@router.post("/", status_code=201)
async def create_template(
    body: TemplateCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Factory).where(Factory.id == body.factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Factory not found")

    template = DeductionTemplate(
        farmer_id=farmer.id,
        factory_id=body.factory_id,
        name=body.name,
        default_amount=body.default_amount,
        is_fixed=body.is_fixed,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return {
        "status": "success",
        "data": _serialize(template),
        "message": "Template created",
    }


@router.get("/")
async def list_templates(
    factory_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(DeductionTemplate).where(DeductionTemplate.farmer_id == farmer.id)
    if factory_id:
        stmt = stmt.where(DeductionTemplate.factory_id == factory_id)

    result = await db.execute(stmt)
    templates = result.scalars().all()
    return {
        "status": "success",
        "data": [_serialize(t) for t in templates],
        "message": f"{len(templates)} templates found",
    }


@router.delete("/{template_id}")
async def delete_template(
    template_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(DeductionTemplate).where(
            DeductionTemplate.id == template_id,
            DeductionTemplate.farmer_id == farmer.id,
        )
    )
    template = result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    await db.delete(template)
    await db.commit()
    return {"status": "success", "data": None, "message": "Template deleted"}


def _serialize(t: DeductionTemplate) -> dict:
    return {
        "id": str(t.id),
        "factory_id": str(t.factory_id),
        "name": t.name,
        "default_amount": float(t.default_amount),
        "is_fixed": t.is_fixed,
    }
