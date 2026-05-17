"""Delivery routes — CRUD, allocation, and dashboard production stats."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.models.delivery import Delivery, DeliveryAllocation
from app.schemas.delivery import DeliveryCreate, AllocateRequest

router = APIRouter()


@router.post("/", status_code=201)
async def create_delivery(
    body: DeliveryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    # Verify factory belongs to farmer
    res = await db.execute(
        select(Factory).where(Factory.id == body.factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Factory not found")

    delivery = Delivery(
        farmer_id=farmer.id,
        factory_id=body.factory_id,
        date=body.date,
        total_kilos=body.total_kilos,
        source="manual",
    )
    db.add(delivery)
    await db.flush()  # get delivery.id before allocating

    if body.field_id:
        db.add(DeliveryAllocation(
            delivery_id=delivery.id,
            field_id=body.field_id,
            kilos=body.total_kilos,
        ))
        delivery.is_allocated = True

    await db.commit()
    await db.refresh(delivery)
    return {
        "status": "success",
        "data": _serialize(delivery),
        "message": "Delivery created",
    }


@router.get("/dashboard/production")
async def production_dashboard(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Delivery.farmer_id == farmer.id, Delivery.is_active == True]
    if start_date:
        conditions.append(Delivery.date >= start_date)
    if end_date:
        conditions.append(Delivery.date <= end_date)

    # Daily totals
    daily_result = await db.execute(
        select(Delivery.date, func.sum(Delivery.total_kilos).label("total_kilos"))
        .where(and_(*conditions))
        .group_by(Delivery.date)
        .order_by(Delivery.date)
    )
    daily = [{"date": str(r.date), "total_kilos": float(r.total_kilos)} for r in daily_result]

    # Monthly totals
    monthly_result = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("month"),
            func.sum(Delivery.total_kilos).label("total_kilos"),
        )
        .where(and_(*conditions))
        .group_by(text("1"))
        .order_by(text("1"))
    )
    monthly = [{"month": str(r.month)[:7], "total_kilos": float(r.total_kilos)} for r in monthly_result]

    # Grand total
    total_res = await db.execute(
        select(func.sum(Delivery.total_kilos)).where(and_(*conditions))
    )
    total_kilos = float(total_res.scalar() or 0)

    return {
        "status": "success",
        "data": {"daily": daily, "monthly": monthly, "total_kilos": total_kilos},
        "message": "OK",
    }


@router.get("/")
async def list_deliveries(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    field_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    if field_id:
        # Join through allocations
        stmt = (
            select(Delivery)
            .join(DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                Delivery.farmer_id == farmer.id,
                Delivery.is_active == True,
                DeliveryAllocation.field_id == field_id,
            )
        )
    else:
        stmt = select(Delivery).where(Delivery.farmer_id == farmer.id, Delivery.is_active == True)

    if start_date:
        stmt = stmt.where(Delivery.date >= start_date)
    if end_date:
        stmt = stmt.where(Delivery.date <= end_date)
    if factory_id:
        stmt = stmt.where(Delivery.factory_id == factory_id)

    result = await db.execute(stmt.order_by(Delivery.date.desc()))
    deliveries = result.scalars().all()
    return {
        "status": "success",
        "data": [_serialize(d) for d in deliveries],
        "message": f"{len(deliveries)} deliveries found",
    }


@router.get("/{delivery_id}")
async def get_delivery(
    delivery_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Delivery).where(
            Delivery.id == delivery_id,
            Delivery.farmer_id == farmer.id,
            Delivery.is_active == True,
        )
    )
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    # Load allocations
    alloc_res = await db.execute(
        select(DeliveryAllocation).where(DeliveryAllocation.delivery_id == delivery_id)
    )
    allocations = alloc_res.scalars().all()

    data = _serialize(delivery)
    data["allocations"] = [
        {"field_id": str(a.field_id), "kilos": float(a.kilos)} for a in allocations
    ]
    return {"status": "success", "data": data, "message": "OK"}


@router.put("/{delivery_id}")
async def update_delivery(
    delivery_id: UUID,
    body: DeliveryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Delivery).where(
            Delivery.id == delivery_id,
            Delivery.farmer_id == farmer.id,
            Delivery.is_active == True,
        )
    )
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    # Verify factory
    res = await db.execute(
        select(Factory).where(Factory.id == body.factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Factory not found")

    delivery.date = body.date
    delivery.total_kilos = body.total_kilos
    delivery.factory_id = body.factory_id
    await db.commit()
    await db.refresh(delivery)
    return {"status": "success", "data": _serialize(delivery), "message": "Delivery updated"}


@router.delete("/{delivery_id}")
async def delete_delivery(
    delivery_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Delivery).where(
            Delivery.id == delivery_id,
            Delivery.farmer_id == farmer.id,
            Delivery.is_active == True,
        )
    )
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")
    delivery.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Delivery deleted"}


@router.post("/{delivery_id}/allocate")
async def allocate_delivery(
    delivery_id: UUID,
    body: AllocateRequest,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Delivery).where(
            Delivery.id == delivery_id,
            Delivery.farmer_id == farmer.id,
            Delivery.is_active == True,
        )
    )
    delivery = result.scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found")

    total_alloc = sum(item.kilos for item in body.allocations)
    if abs(total_alloc - delivery.total_kilos) > Decimal("0.01"):
        raise HTTPException(
            status_code=400,
            detail=f"Allocation sum {total_alloc} does not match delivery total {delivery.total_kilos}",
        )

    # Remove existing allocations if re-allocating
    existing = await db.execute(
        select(DeliveryAllocation).where(DeliveryAllocation.delivery_id == delivery_id)
    )
    for alloc in existing.scalars().all():
        await db.delete(alloc)

    for item in body.allocations:
        db.add(DeliveryAllocation(
            delivery_id=delivery_id,
            field_id=item.field_id,
            kilos=item.kilos,
        ))

    delivery.is_allocated = True
    await db.commit()
    return {"status": "success", "data": None, "message": "Delivery allocated"}


def _serialize(d: Delivery) -> dict:
    return {
        "id": str(d.id),
        "factory_id": str(d.factory_id),
        "date": str(d.date),
        "total_kilos": float(d.total_kilos),
        "source": d.source,
        "is_allocated": d.is_allocated,
        "is_active": d.is_active,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }
