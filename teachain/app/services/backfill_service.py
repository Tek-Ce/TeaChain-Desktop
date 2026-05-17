"""One-time backfill service — run once after migration 3.

Populates new columns on existing inventory, input_allocation,
and field records. Idempotent: safe to run multiple times.

Usage:
    cd backend
    .venv/bin/python -m app.services.backfill_service
"""
import asyncio
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.services.fertilizer_lookup_service import lookup

log = logging.getLogger(__name__)


async def run_backfill(db: AsyncSession) -> dict:
    from app.models.inventory import Inventory, InputAllocation
    from app.models.field import Field
    from app.models.pruning import PruningRecord
    from app.models.weather import WeatherData
    from app.models.delivery import Delivery, DeliveryAllocation

    stats = {
        "inventory_enriched": 0,
        "allocations_enriched": 0,
        "phases_updated": 0,
    }

    # ── 1. Inventory nutrient backfill ────────────────────────────────────────
    inv_res = await db.execute(
        select(Inventory).where(
            Inventory.is_active == True,
            Inventory.nutrient_n_pct == None,  # not yet enriched
        )
    )
    items = inv_res.scalars().all()

    for item in items:
        match = lookup(item.item_name)
        if match and match.get("item_type") == "fertilizer":
            item.item_type = "fertilizer"
            item.fertilizer_formulation = match.get("formulation")
            item.nutrient_n_pct = match.get("n")
            item.nutrient_p_pct = match.get("p")
            item.nutrient_k_pct = match.get("k")
            item.nutrient_s_pct = match.get("s")
            stats["inventory_enriched"] += 1

        # Fix remaining_qty: quantity - sum(allocated)
        alloc_sum_res = await db.execute(
            select(func.sum(InputAllocation.quantity)).where(
                InputAllocation.inventory_id == item.id
            )
        )
        allocated = float(alloc_sum_res.scalar() or 0)
        corrected = max(0.0, float(item.quantity) - allocated)
        item.remaining_qty = corrected  # type: ignore[assignment]

    await db.flush()

    # ── 2. Input allocation enrichment ────────────────────────────────────────
    alloc_res = await db.execute(
        select(InputAllocation, Inventory, Field)
        .join(Inventory, InputAllocation.inventory_id == Inventory.id)
        .join(Field, InputAllocation.field_id == Field.id)
        .where(
            Inventory.item_type == "fertilizer",
            InputAllocation.n_applied_kg == None,
        )
    )
    rows = alloc_res.all()

    for alloc, inv, field in rows:
        n_pct = float(inv.nutrient_n_pct or 0)
        qty = float(alloc.quantity)
        acreage = float(field.acreage) if field.acreage else 1.0

        n_applied = qty * (n_pct / 100)
        n_per_acre = n_applied / acreage if acreage else 0.0

        alloc.n_applied_kg = n_applied   # type: ignore[assignment]
        alloc.n_per_acre = n_per_acre    # type: ignore[assignment]

        # Rainfall 7 days after allocation
        rain_end = alloc.date + timedelta(days=7)
        rain_res = await db.execute(
            select(func.sum(WeatherData.rainfall_mm)).where(
                WeatherData.date >= alloc.date,
                WeatherData.date <= rain_end,
            )
        )
        rainfall = float(rain_res.scalar() or 0)
        alloc.rainfall_7d_after = rainfall  # type: ignore[assignment]
        stats["allocations_enriched"] += 1

    await db.flush()

    # ── 3. Pruning phase classification for all active fields ─────────────────
    # Import here to avoid circular import at module level
    from app.services.pruning_phase_service import classify_pruning_phase

    field_res = await db.execute(
        select(Field).where(Field.is_active == True)
    )
    fields = field_res.scalars().all()

    for field in fields:
        phase = await classify_pruning_phase(db, field.id)
        if field.pruning_phase != phase:
            field.pruning_phase = phase  # type: ignore[assignment]
            stats["phases_updated"] += 1

    await db.commit()
    log.info("Backfill complete: %s", stats)
    return stats


async def _main():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        result = await run_backfill(session)
        print("Backfill result:", result)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
