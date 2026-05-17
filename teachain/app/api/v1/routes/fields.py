"""Field routes — full CRUD + yield endpoint, scoped to farmer."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.field import Field
from app.models.delivery import DeliveryAllocation, Delivery
from app.schemas.field import FieldCreate, FieldResponse

router = APIRouter()


@router.post("/", status_code=201)
async def create_field(
    body: FieldCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    field = Field(
        farmer_id=farmer.id,
        name=body.name,
        acreage=body.acreage,
        location=body.location,
        status=body.status,
        is_rented=body.is_rented,
    )
    db.add(field)
    await db.commit()
    await db.refresh(field)
    return {"status": "success", "data": FieldResponse.model_validate(field), "message": "Field created"}


@router.get("/")
async def list_fields(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Field).where(Field.farmer_id == farmer.id, Field.is_active == True)
    )
    fields = result.scalars().all()
    return {
        "status": "success",
        "data": [FieldResponse.model_validate(f) for f in fields],
        "message": f"{len(fields)} fields found",
    }


@router.get("/{field_id}/yield")
async def get_field_yield(
    field_id: UUID,
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")

    conditions = [
        DeliveryAllocation.field_id == field_id,
        Delivery.is_active == True,
        Delivery.farmer_id == farmer.id,
    ]
    if start_date:
        conditions.append(Delivery.date >= start_date)
    if end_date:
        conditions.append(Delivery.date <= end_date)

    total_res = await db.execute(
        select(func.sum(DeliveryAllocation.kilos))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(and_(*conditions))
    )
    total_kilos = total_res.scalar() or Decimal("0")
    yield_per_acre = total_kilos / field.acreage if field.acreage else Decimal("0")

    # Monthly breakdown for FieldDetail chart
    monthly_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("month"),
            func.sum(DeliveryAllocation.kilos).label("kilos"),
        )
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(and_(*conditions))
        .group_by(text("1"))
        .order_by(text("1"))
    )
    monthly = [
        {
            "month": str(r.month)[:7],
            "total_kilos": float(r.kilos),
            "yield_per_acre": round(float(r.kilos) / float(field.acreage), 2) if field.acreage else 0,
        }
        for r in monthly_res
    ]

    return {
        "status": "success",
        "data": {
            "field_id": str(field_id),
            "field_name": field.name,
            "acreage": float(field.acreage),
            "total_kilos": float(total_kilos),
            "yield_per_acre": float(yield_per_acre),
            "monthly": monthly,
        },
        "message": "OK",
    }


@router.get("/{field_id}")
async def get_field(
    field_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")
    return {"status": "success", "data": FieldResponse.model_validate(field), "message": "OK"}


@router.put("/{field_id}")
async def update_field(
    field_id: UUID,
    body: FieldCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")
    field.name = body.name
    field.acreage = body.acreage
    field.location = body.location
    field.status = body.status
    await db.commit()
    await db.refresh(field)
    return {"status": "success", "data": FieldResponse.model_validate(field), "message": "Field updated"}


@router.delete("/{field_id}")
async def delete_field(
    field_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field = result.scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")
    field.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Field deleted"}
