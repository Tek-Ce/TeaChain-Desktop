"""Inventory routes — purchase, allocate, and track input items."""
from datetime import timedelta
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.field import Field
from app.models.inventory import Inventory, InputAllocation
from app.models.weather import WeatherData
from app.schemas.inventory import InventoryCreate, AllocateInventoryRequest, AdjustStockRequest
from app.services.fertilizer_lookup_service import lookup

router = APIRouter()


def _serialize(item: Inventory) -> dict:
    low_stock = float(item.remaining_qty) < float(item.quantity) * 0.2
    return {
        "id": str(item.id),
        "item_type": item.item_type,
        "item_name": item.item_name,
        "quantity": float(item.quantity),
        "remaining_qty": float(item.remaining_qty),
        "unit": item.unit,
        "cost": float(item.cost),
        "purchase_date": str(item.purchase_date),
        "fertilizer_formulation": item.fertilizer_formulation,
        "nutrient_n_pct": float(item.nutrient_n_pct) if item.nutrient_n_pct is not None else None,
        "nutrient_p_pct": float(item.nutrient_p_pct) if item.nutrient_p_pct is not None else None,
        "nutrient_k_pct": float(item.nutrient_k_pct) if item.nutrient_k_pct is not None else None,
        "nutrient_s_pct": float(item.nutrient_s_pct) if item.nutrient_s_pct is not None else None,
        "low_stock": low_stock,
        "is_active": item.is_active,
    }


@router.post("/", status_code=201)
async def purchase_inventory(
    body: InventoryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    item_type = body.item_type
    formulation = body.fertilizer_formulation
    n_pct = body.nutrient_n_pct
    p_pct = body.nutrient_p_pct
    k_pct = body.nutrient_k_pct
    s_pct = body.nutrient_s_pct

    # Auto-detect fertilizer profile from name
    match = lookup(body.item_name)
    if match and match.get("item_type") == "fertilizer":
        item_type = "fertilizer"
        formulation = formulation or match.get("formulation")
        n_pct = n_pct if n_pct is not None else match.get("n")
        p_pct = p_pct if p_pct is not None else match.get("p")
        k_pct = k_pct if k_pct is not None else match.get("k")
        s_pct = s_pct if s_pct is not None else match.get("s")

    item = Inventory(
        farmer_id=farmer.id,
        item_type=item_type,
        item_name=body.item_name,
        quantity=body.quantity,
        remaining_qty=body.quantity,
        unit=body.unit,
        cost=body.cost,
        purchase_date=body.purchase_date,
        fertilizer_formulation=formulation,
        nutrient_n_pct=n_pct,
        nutrient_p_pct=p_pct,
        nutrient_k_pct=k_pct,
        nutrient_s_pct=s_pct,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return {"status": "success", "data": _serialize(item), "message": "Inventory item added"}


@router.get("/")
async def list_inventory(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Inventory).where(Inventory.farmer_id == farmer.id, Inventory.is_active == True)
        .order_by(Inventory.purchase_date.desc())
    )
    items = result.scalars().all()
    return {"status": "success", "data": [_serialize(i) for i in items], "message": f"{len(items)} items"}


@router.put("/{item_id}")
async def update_inventory(
    item_id: UUID,
    body: InventoryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Inventory).where(
            Inventory.id == item_id, Inventory.farmer_id == farmer.id, Inventory.is_active == True,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    item.item_type = body.item_type
    item.item_name = body.item_name
    item.unit = body.unit
    item.cost = body.cost
    item.purchase_date = body.purchase_date

    # Re-run nutrient lookup on name change
    match = lookup(body.item_name)
    if match and match.get("item_type") == "fertilizer":
        item.item_type = "fertilizer"
        item.fertilizer_formulation = body.fertilizer_formulation or match.get("formulation")
        item.nutrient_n_pct = body.nutrient_n_pct if body.nutrient_n_pct is not None else match.get("n")
        item.nutrient_p_pct = body.nutrient_p_pct if body.nutrient_p_pct is not None else match.get("p")
        item.nutrient_k_pct = body.nutrient_k_pct if body.nutrient_k_pct is not None else match.get("k")
        item.nutrient_s_pct = body.nutrient_s_pct if body.nutrient_s_pct is not None else match.get("s")
    else:
        item.fertilizer_formulation = body.fertilizer_formulation
        item.nutrient_n_pct = body.nutrient_n_pct
        item.nutrient_p_pct = body.nutrient_p_pct
        item.nutrient_k_pct = body.nutrient_k_pct
        item.nutrient_s_pct = body.nutrient_s_pct

    await db.commit()
    await db.refresh(item)
    return {"status": "success", "data": _serialize(item), "message": "Item updated"}


@router.delete("/{item_id}")
async def delete_inventory(
    item_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Inventory).where(
            Inventory.id == item_id, Inventory.farmer_id == farmer.id, Inventory.is_active == True,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    item.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Item deleted"}


@router.patch("/{item_id}/adjust")
async def adjust_stock(
    item_id: UUID,
    body: AdjustStockRequest,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Adjust remaining_qty (and total quantity) by a signed amount.
    Use positive values to top up stock for historical data entry."""
    result = await db.execute(
        select(Inventory).where(
            Inventory.id == item_id, Inventory.farmer_id == farmer.id, Inventory.is_active == True,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    new_remaining = float(item.remaining_qty) + float(body.amount)
    if new_remaining < 0:
        raise HTTPException(status_code=400, detail="Adjustment would make remaining stock negative")

    # Bump total quantity proportionally so records stay consistent
    new_quantity = float(item.quantity) + float(body.amount)
    if new_quantity < 0:
        new_quantity = float(item.quantity)

    item.remaining_qty = new_remaining
    item.quantity = new_quantity
    await db.commit()
    await db.refresh(item)
    return {"status": "success", "data": _serialize(item), "message": f"Stock adjusted by {body.amount}"}


@router.post("/{item_id}/allocate", status_code=201)
async def allocate_inventory(
    item_id: UUID,
    body: AllocateInventoryRequest,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Inventory).where(
            Inventory.id == item_id, Inventory.farmer_id == farmer.id, Inventory.is_active == True,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    if body.quantity > item.remaining_qty:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient stock: {item.remaining_qty} {item.unit} remaining",
        )

    # Verify field belongs to farmer
    field_res = await db.execute(
        select(Field).where(Field.id == body.field_id, Field.farmer_id == farmer.id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        raise HTTPException(status_code=404, detail="Field not found")

    # Proportional cost
    cost_attributed = (body.quantity / item.quantity) * item.cost

    # Nutrient computation
    n_applied_kg = None
    n_per_acre = None
    if item.item_type == "fertilizer" and item.nutrient_n_pct is not None:
        n_applied_kg = float(body.quantity) * (float(item.nutrient_n_pct) / 100)
        acreage = float(field.acreage) if field.acreage else 1.0
        n_per_acre = n_applied_kg / acreage if acreage else 0.0

    # Rainfall 7 days after allocation
    rain_end = body.date + timedelta(days=7)
    rain_res = await db.execute(
        select(func.sum(WeatherData.rainfall_mm)).where(
            WeatherData.date >= body.date,
            WeatherData.date <= rain_end,
        )
    )
    rainfall_7d = float(rain_res.scalar() or 0)

    allocation = InputAllocation(
        inventory_id=item_id,
        field_id=body.field_id,
        quantity=body.quantity,
        cost_attributed=cost_attributed,
        date=body.date,
        activity_type=item.item_type,
        n_applied_kg=n_applied_kg,
        n_per_acre=n_per_acre,
        rainfall_7d_after=rainfall_7d if rainfall_7d > 0 else None,
    )
    db.add(allocation)
    item.remaining_qty = item.remaining_qty - body.quantity
    await db.commit()
    await db.refresh(allocation)

    resp = {
        "allocation_id": str(allocation.id),
        "quantity": float(body.quantity),
        "cost_attributed": float(cost_attributed),
        "remaining_qty": float(item.remaining_qty),
    }
    if n_applied_kg is not None:
        resp["n_applied_kg"] = round(n_applied_kg, 3)
        resp["n_per_acre"] = round(n_per_acre, 3)

    return {"status": "success", "data": resp, "message": "Inventory allocated to field"}


@router.get("/{item_id}/history")
async def allocation_history(
    item_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Inventory).where(
            Inventory.id == item_id, Inventory.farmer_id == farmer.id, Inventory.is_active == True,
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Item not found")

    alloc_res = await db.execute(
        select(InputAllocation)
        .where(InputAllocation.inventory_id == item_id)
        .order_by(InputAllocation.date.desc())
    )
    allocations = alloc_res.scalars().all()
    data = [
        {
            "id": str(a.id),
            "field_id": str(a.field_id),
            "quantity": float(a.quantity),
            "cost_attributed": float(a.cost_attributed),
            "date": str(a.date),
            "activity_type": a.activity_type,
            "n_applied_kg": float(a.n_applied_kg) if a.n_applied_kg is not None else None,
            "n_per_acre": float(a.n_per_acre) if a.n_per_acre is not None else None,
            "rainfall_7d_after": float(a.rainfall_7d_after) if a.rainfall_7d_after is not None else None,
        }
        for a in allocations
    ]
    return {"status": "success", "data": data, "message": f"{len(data)} allocations"}
