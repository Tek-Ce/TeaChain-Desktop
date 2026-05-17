"""Pruning service — record pruning events and compute recovery curves."""
from uuid import UUID
from datetime import date, timedelta
from decimal import Decimal
from math import ceil

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.models.field import Field
from app.models.pruning import PruningRecord
from app.models.expense import Expense
from app.models.delivery import Delivery, DeliveryAllocation


async def record_pruning(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    pruning_date: date,
    cost: Decimal,
    notes: str | None,
    prune_start_date: date | None = None,
    prune_end_date: date | None = None,
) -> PruningRecord:
    field_res = await db.execute(select(Field).where(Field.id == field_id))
    field = field_res.scalar_one_or_none()

    start = prune_start_date or pruning_date
    if prune_end_date:
        end = prune_end_date
    elif field:
        # Estimate: ~5 days per acre, minimum 7 days
        days = max(7, ceil(float(field.acreage) * 5))
        end = start + timedelta(days=days)
    else:
        end = start + timedelta(days=14)

    pruning = PruningRecord(
        farmer_id=farmer_id,
        field_id=field_id,
        date=pruning_date,
        prune_start_date=start,
        prune_end_date=end,
        cost=cost,
        notes=notes,
    )
    db.add(pruning)
    await db.flush()

    if field:
        field.status = "pruned"
        field.pruning_phase = "active_pruning"

    if cost is not None:
        expense = Expense(
            farmer_id=farmer_id,
            field_id=field_id,
            category="pruning",
            amount=cost,
            description=notes or "Pruning event",
            date=pruning_date,
            is_activity_linked=True,
        )
        db.add(expense)
    await db.commit()
    await db.refresh(pruning)
    return pruning


async def _monthly_kg_per_acre(
    db: AsyncSession,
    field_id: UUID,
    field_acreage: Decimal,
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
    return total / float(field_acreage) if field_acreage else 0.0


async def get_recovery_curve(db: AsyncSession, pruning_id: UUID) -> dict:
    pruning_res = await db.execute(
        select(PruningRecord).where(PruningRecord.id == pruning_id, PruningRecord.is_active == True)
    )
    pruning = pruning_res.scalar_one_or_none()
    if not pruning:
        return {}

    field_res = await db.execute(select(Field).where(Field.id == pruning.field_id))
    field = field_res.scalar_one_or_none()
    if not field:
        return {}

    prune_end = pruning.prune_end_date or pruning.date

    # Pre-pruning baseline: 90 days before pruning start
    prune_start = pruning.prune_start_date or pruning.date
    pre_start = prune_start - timedelta(days=90)
    pre_avg = await _monthly_kg_per_acre(db, field.id, field.acreage, pre_start, prune_start - timedelta(days=1))

    # First post-pruning delivery
    first_del_res = await db.execute(
        select(func.min(Delivery.date))
        .join(DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field.id,
            Delivery.is_active == True,
            Delivery.date > prune_end,
        )
    )
    first_post = first_del_res.scalar()
    zero_yield_weeks = None
    if first_post:
        zero_yield_weeks = round((first_post - prune_end).days / 7, 1)

    # Progressive plucking area reduction during active pruning
    plucking_area = []
    if pruning.prune_start_date and pruning.prune_end_date:
        total_days = max(1, (pruning.prune_end_date - pruning.prune_start_date).days)
        for d in range(0, total_days + 1, max(1, total_days // 10)):
            frac = max(0.0, 1.0 - d / total_days)
            plucking_area.append({
                "date": str(pruning.prune_start_date + timedelta(days=d)),
                "plucking_fraction": round(frac, 2),
            })
        plucking_area.append({"date": str(pruning.prune_end_date), "plucking_fraction": 0.0})

    # 12-month recovery curve
    monthly_curve = []
    ref_date = first_post or prune_end
    cumulative_kg_lost = 0.0
    for i in range(12):
        month_start = date(
            ref_date.year + (ref_date.month + i - 1) // 12,
            ((ref_date.month + i - 1) % 12) + 1,
            1,
        )
        if month_start.month == 12:
            month_end = date(month_start.year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(month_start.year, month_start.month + 1, 1) - timedelta(days=1)

        actual_kg = await _monthly_kg_per_acre(db, field.id, field.acreage, month_start, month_end)
        deficit = max(0.0, pre_avg - actual_kg)
        cumulative_kg_lost += deficit
        recovery_pct = (actual_kg / pre_avg * 100) if pre_avg > 0 else None

        monthly_curve.append({
            "month": str(month_start)[:7],
            "pre_avg_kg_per_acre": round(pre_avg, 2),
            "actual_kg_per_acre": round(actual_kg, 2),
            "recovery_pct": round(recovery_pct, 1) if recovery_pct is not None else None,
            "cumulative_kg_lost": round(cumulative_kg_lost, 2),
        })

    return {
        "pruning_date": str(pruning.date),
        "prune_start_date": str(pruning.prune_start_date) if pruning.prune_start_date else None,
        "prune_end_date": str(pruning.prune_end_date) if pruning.prune_end_date else None,
        "pre_baseline_kg_per_acre": round(pre_avg, 2),
        "zero_yield_weeks": zero_yield_weeks,
        "first_post_pruning_delivery": str(first_post) if first_post else None,
        "plucking_area_reduction": plucking_area,
        "monthly_curve": monthly_curve,
    }
