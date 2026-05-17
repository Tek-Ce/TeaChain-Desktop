"""Fertilizer service — measure impact of fertilizer applications on yield (kg)."""
from uuid import UUID
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.models.field import Field
from app.models.inventory import Inventory, InputAllocation
from app.models.delivery import Delivery, DeliveryAllocation


async def _avg_kg_per_acre(
    db: AsyncSession,
    field_id: UUID,
    acreage: Decimal,
    start: date,
    end: date,
) -> float:
    res = await db.execute(
        select(func.sum(DeliveryAllocation.kilos))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field_id,
            Delivery.is_active == True,
            Delivery.date >= start,
            Delivery.date <= end,
        )
    )
    total = float(res.scalar() or 0)
    return (total / float(acreage)) if acreage else 0.0


def _rainfall_context(mm: float | None) -> str:
    if mm is None:
        return "unknown"
    if mm > 15:
        return "adequate"
    if mm >= 5:
        return "moderate"
    return "dry"


async def get_impact(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> list[dict]:
    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return []

    conditions = [
        InputAllocation.field_id == field_id,
        InputAllocation.activity_type == "fertilizer",
    ]
    if start_date:
        conditions.append(InputAllocation.date >= start_date)
    if end_date:
        conditions.append(InputAllocation.date <= end_date)

    alloc_res = await db.execute(
        select(InputAllocation).where(and_(*conditions)).order_by(InputAllocation.date)
    )
    allocations = alloc_res.scalars().all()

    result = []
    for alloc in allocations:
        alloc_date = alloc.date
        pre_kg = await _avg_kg_per_acre(db, field_id, field.acreage,
                                        alloc_date - timedelta(days=60),
                                        alloc_date - timedelta(days=1))
        post_kg = await _avg_kg_per_acre(db, field_id, field.acreage,
                                         alloc_date + timedelta(days=1),
                                         alloc_date + timedelta(days=60))
        kg_change = post_kg - pre_kg
        kg_gain_total = kg_change * float(field.acreage)

        inv_res = await db.execute(select(Inventory).where(Inventory.id == alloc.inventory_id))
        inv = inv_res.scalar_one_or_none()

        rainfall_val = float(alloc.rainfall_7d_after) if alloc.rainfall_7d_after is not None else None

        result.append({
            "allocation_id": str(alloc.id),
            "allocation_date": str(alloc_date),
            "item_name": inv.item_name if inv else "Unknown",
            "fertilizer_type": inv.item_name if inv else None,
            "fertilizer_formulation": inv.fertilizer_formulation if inv else None,
            "quantity": float(alloc.quantity),
            "n_per_acre": float(alloc.n_per_acre) if alloc.n_per_acre is not None else None,
            "pre_kg_per_acre": round(pre_kg, 2),
            "post_kg_per_acre": round(post_kg, 2),
            "kg_change_per_acre": round(kg_change, 2),
            "kg_gain_total": round(kg_gain_total, 2),
            "cost_attributed": float(alloc.cost_attributed),
            "rainfall_7d_after": rainfall_val,
            "rainfall_context": _rainfall_context(rainfall_val),
        })

    return result


async def get_type_comparison(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
) -> list[dict]:
    """Compare fertilizer types by avg kg/acre gain and N efficiency."""
    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return []

    impacts = await get_impact(db, farmer_id, field_id)
    if not impacts:
        return []

    # Group by fertilizer type (use formulation if available, else item_name)
    groups: dict[str, list[dict]] = {}
    for ev in impacts:
        key = ev.get("fertilizer_formulation") or ev.get("fertilizer_type") or "Unknown"
        groups.setdefault(key, []).append(ev)

    result = []
    for ftype, events in groups.items():
        kg_changes = [e["kg_change_per_acre"] for e in events]
        n_values = [e["n_per_acre"] for e in events if e.get("n_per_acre") is not None]
        rain_values = [e["rainfall_7d_after"] for e in events if e.get("rainfall_7d_after") is not None]
        avg_kg = sum(kg_changes) / len(kg_changes)
        avg_n = sum(n_values) / len(n_values) if n_values else None
        efficiency = avg_kg / avg_n if avg_n and avg_n > 0 else None

        # Best calendar month for this type
        month_scores: dict[int, list[float]] = {}
        for ev in events:
            m = int(ev["allocation_date"][5:7])
            month_scores.setdefault(m, []).append(ev["kg_change_per_acre"])
        best_month = max(month_scores, key=lambda m: sum(month_scores[m]) / len(month_scores[m])) if month_scores else None

        result.append({
            "fertilizer_type": ftype,
            "event_count": len(events),
            "avg_kg_change_per_acre": round(avg_kg, 2),
            "avg_n_per_acre": round(avg_n, 2) if avg_n is not None else None,
            "avg_efficiency_kg_per_kg_n": round(efficiency, 2) if efficiency is not None else None,
            "avg_rainfall_7d": round(sum(rain_values) / len(rain_values), 1) if rain_values else None,
            "best_month": best_month,
        })

    result.sort(key=lambda x: x["avg_efficiency_kg_per_kg_n"] or 0, reverse=True)
    return result


async def get_seasonal_impact(db: AsyncSession, farmer_id: UUID) -> list[dict]:
    """Month × fertilizer_type → avg kg_change_per_acre."""
    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()

    # month -> type -> [changes]
    data: dict[int, dict[str, list[float]]] = {m: {} for m in range(1, 13)}

    for field in fields:
        alloc_res = await db.execute(
            select(InputAllocation).where(
                InputAllocation.field_id == field.id,
                InputAllocation.activity_type == "fertilizer",
            ).order_by(InputAllocation.date)
        )
        allocations = alloc_res.scalars().all()

        for alloc in allocations:
            pre_kg = await _avg_kg_per_acre(db, field.id, field.acreage,
                                            alloc.date - timedelta(days=60),
                                            alloc.date - timedelta(days=1))
            post_kg = await _avg_kg_per_acre(db, field.id, field.acreage,
                                             alloc.date + timedelta(days=1),
                                             alloc.date + timedelta(days=60))
            change = post_kg - pre_kg
            month = alloc.date.month

            inv_res = await db.execute(select(Inventory).where(Inventory.id == alloc.inventory_id))
            inv = inv_res.scalar_one_or_none()
            ftype = (inv.fertilizer_formulation or inv.item_name) if inv else "Unknown"

            data[month].setdefault(ftype, []).append(change)

    result = []
    for month, types in data.items():
        if not types:
            continue
        type_breakdown = []
        for ftype, changes in types.items():
            type_breakdown.append({
                "fertilizer_type": ftype,
                "event_count": len(changes),
                "avg_kg_change_per_acre": round(sum(changes) / len(changes), 2),
            })
        # Overall month average
        all_changes = [c for ch in types.values() for c in ch]
        result.append({
            "month": month,
            "event_count": len(all_changes),
            "avg_kg_change_per_acre": round(sum(all_changes) / len(all_changes), 2),
            "by_type": type_breakdown,
        })

    result.sort(key=lambda x: x["avg_kg_change_per_acre"], reverse=True)
    return result
