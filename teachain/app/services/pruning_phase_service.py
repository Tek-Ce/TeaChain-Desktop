"""Pruning phase classifier — determines which lifecycle phase a field is in.

Phases:
  mature         — steady state, >12 months post-recovery (default)
  active_pruning — today is between prune_start_date and prune_end_date
  zero_yield     — pruning done, waiting for first post-pruning delivery
  recovery       — first delivery received but yield < 90% of pre-pruning baseline
  decline        — yield < 85% of post-recovery peak (time to plan next prune)
"""
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.pruning import PruningRecord
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.field import Field


async def _avg_kg_per_acre(
    db: AsyncSession,
    field_id: UUID,
    acreage: float,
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
    days = max(1, (end - start).days + 1)
    # normalise to per-30-day rate
    return (total / acreage) * (30 / days) if acreage else 0.0


async def classify_pruning_phase(db: AsyncSession, field_id: UUID) -> str:
    """Return the current pruning phase string for a field."""
    today = date.today()

    # Get last pruning record
    prune_res = await db.execute(
        select(PruningRecord)
        .where(PruningRecord.field_id == field_id, PruningRecord.is_active == True)
        .order_by(PruningRecord.date.desc())
        .limit(1)
    )
    last_prune = prune_res.scalar_one_or_none()

    if not last_prune:
        return "mature"

    start = last_prune.prune_start_date or last_prune.date
    end = last_prune.prune_end_date or (start + timedelta(days=14))

    # Phase: active pruning
    if start <= today <= end:
        return "active_pruning"

    if today <= end:
        return "active_pruning"

    # After pruning completed — check for first post-pruning delivery
    first_del_res = await db.execute(
        select(func.min(Delivery.date))
        .join(DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field_id,
            Delivery.is_active == True,
            Delivery.date > end,
        )
    )
    first_post = first_del_res.scalar()

    if not first_post:
        return "zero_yield"

    # Get field acreage
    field_res = await db.execute(select(Field).where(Field.id == field_id))
    field = field_res.scalar_one_or_none()
    acreage = float(field.acreage) if field and field.acreage else 1.0

    # Pre-pruning baseline: 90 days before start
    pre_baseline = await _avg_kg_per_acre(
        db, field_id, acreage,
        start - timedelta(days=90),
        start - timedelta(days=1),
    )

    # Current yield: last 30 days
    current_yield = await _avg_kg_per_acre(
        db, field_id, acreage,
        today - timedelta(days=30),
        today,
    )

    # Recovery: yield < 90% of pre-pruning baseline
    if pre_baseline > 0 and current_yield < pre_baseline * 0.9:
        return "recovery"

    # Decline: yield < 85% of post-recovery peak (check since first_post_date)
    peak_res = await db.execute(
        select(func.max(DeliveryAllocation.kilos))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field_id,
            Delivery.is_active == True,
            Delivery.date >= first_post,
        )
    )
    peak_delivery = float(peak_res.scalar() or 0)
    if peak_delivery > 0:
        # Current single-delivery level (last 30 days sum)
        recent_res = await db.execute(
            select(func.sum(DeliveryAllocation.kilos))
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                DeliveryAllocation.field_id == field_id,
                Delivery.is_active == True,
                Delivery.date >= today - timedelta(days=30),
            )
        )
        recent_total = float(recent_res.scalar() or 0)
        if recent_total < peak_delivery * 0.85:
            return "decline"

    return "mature"


async def update_field_phase(db: AsyncSession, field_id: UUID) -> str:
    """Classify and persist the phase on the field record. Returns new phase."""
    phase = await classify_pruning_phase(db, field_id)
    from datetime import datetime, timezone
    field_res = await db.execute(select(Field).where(Field.id == field_id))
    field = field_res.scalar_one_or_none()
    if field:
        field.pruning_phase = phase  # type: ignore[assignment]
        field.last_phase_update = datetime.now(timezone.utc)  # type: ignore[assignment]
        await db.commit()
    return phase
