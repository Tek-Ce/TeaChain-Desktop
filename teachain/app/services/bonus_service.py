"""Bonus service — factory auction bonus lifecycle.

Flow:
  1. Farmer sets factory bonus policy (frequency: annual/semi_annual/quarterly).
  2. When factory declares bonus price per kg, farmer records it via record_bonus().
     The system auto-computes total_kilos from deliveries in the period.
  3. Farmer reviews and confirms (two-step, like payments).
  4. Confirmed bonuses are included in income totals.
"""
from uuid import UUID
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.models.bonus import FactoryBonusPolicy, BonusPayment
from app.models.factory import Factory
from app.models.delivery import Delivery


# ── Policy CRUD ───────────────────────────────────────────────────────────────

async def get_policy(db: AsyncSession, farmer_id: UUID, factory_id: UUID) -> FactoryBonusPolicy | None:
    res = await db.execute(
        select(FactoryBonusPolicy).where(
            FactoryBonusPolicy.farmer_id == farmer_id,
            FactoryBonusPolicy.factory_id == factory_id,
            FactoryBonusPolicy.is_active == True,
        )
    )
    return res.scalar_one_or_none()


async def list_policies(db: AsyncSession, farmer_id: UUID) -> list[dict]:
    res = await db.execute(
        select(FactoryBonusPolicy, Factory)
        .join(Factory, FactoryBonusPolicy.factory_id == Factory.id)
        .where(
            FactoryBonusPolicy.farmer_id == farmer_id,
            FactoryBonusPolicy.is_active == True,
        )
        .order_by(Factory.name)
    )
    return [
        {
            "id": str(p.id),
            "factory_id": str(p.factory_id),
            "factory_name": f.name,
            "frequency": p.frequency,
            "notes": p.notes,
        }
        for p, f in res.all()
    ]


async def upsert_policy(
    db: AsyncSession,
    farmer_id: UUID,
    factory_id: UUID,
    frequency: str,
    notes: Optional[str] = None,
) -> FactoryBonusPolicy:
    """Create or update the bonus policy for a factory."""
    existing = await get_policy(db, farmer_id, factory_id)
    if existing:
        existing.frequency = frequency  # type: ignore[assignment]
        existing.notes = notes  # type: ignore[assignment]
        await db.commit()
        await db.refresh(existing)
        return existing
    policy = FactoryBonusPolicy(
        farmer_id=farmer_id,
        factory_id=factory_id,
        frequency=frequency,
        notes=notes,
    )
    db.add(policy)
    await db.commit()
    await db.refresh(policy)
    return policy


async def delete_policy(db: AsyncSession, farmer_id: UUID, policy_id: UUID) -> bool:
    res = await db.execute(
        select(FactoryBonusPolicy).where(
            FactoryBonusPolicy.id == policy_id,
            FactoryBonusPolicy.farmer_id == farmer_id,
        )
    )
    policy = res.scalar_one_or_none()
    if not policy:
        return False
    policy.is_active = False  # type: ignore[assignment]
    await db.commit()
    return True


# ── Period helpers ─────────────────────────────────────────────────────────────

FREQUENCY_LABEL = {
    "annual": "Annual",
    "semi_annual": "Semi-Annual",
    "quarterly": "Quarterly",
}


def period_months(frequency: str) -> int:
    """Return expected months per bonus period."""
    return {"annual": 12, "semi_annual": 6, "quarterly": 3}.get(frequency, 12)


def suggest_periods(frequency: str, reference_year: int) -> list[dict]:
    """Return list of standard period start/end for a given year and frequency."""
    if frequency == "annual":
        return [{"start": date(reference_year, 1, 1), "end": date(reference_year, 12, 31),
                 "label": f"Full Year {reference_year}"}]
    if frequency == "semi_annual":
        return [
            {"start": date(reference_year, 1, 1), "end": date(reference_year, 6, 30),
             "label": f"H1 {reference_year}"},
            {"start": date(reference_year, 7, 1), "end": date(reference_year, 12, 31),
             "label": f"H2 {reference_year}"},
        ]
    # quarterly
    return [
        {"start": date(reference_year, 1, 1), "end": date(reference_year, 3, 31),
         "label": f"Q1 {reference_year}"},
        {"start": date(reference_year, 4, 1), "end": date(reference_year, 6, 30),
         "label": f"Q2 {reference_year}"},
        {"start": date(reference_year, 7, 1), "end": date(reference_year, 9, 30),
         "label": f"Q3 {reference_year}"},
        {"start": date(reference_year, 10, 1), "end": date(reference_year, 12, 31),
         "label": f"Q4 {reference_year}"},
    ]


# ── Bonus payment CRUD ────────────────────────────────────────────────────────

async def _compute_kilos(
    db: AsyncSession,
    farmer_id: UUID,
    factory_id: UUID,
    period_start: date,
    period_end: date,
) -> float:
    """Sum delivery kilos for a factory in a period."""
    res = await db.execute(
        select(func.sum(Delivery.total_kilos)).where(
            Delivery.farmer_id == farmer_id,
            Delivery.factory_id == factory_id,
            Delivery.is_active == True,
            Delivery.date >= period_start,
            Delivery.date <= period_end,
        )
    )
    return float(res.scalar() or 0)


async def record_bonus(
    db: AsyncSession,
    farmer_id: UUID,
    factory_id: UUID,
    period_start: date,
    period_end: date,
    bonus_price_per_kg: float,
    notes: Optional[str] = None,
) -> dict:
    """Record a new bonus payment. Total kilos are auto-computed from deliveries."""
    # Look up active policy
    policy = await get_policy(db, farmer_id, factory_id)

    # Compute deliveries in period
    total_kilos = await _compute_kilos(db, farmer_id, factory_id, period_start, period_end)
    total_bonus = total_kilos * bonus_price_per_kg

    bonus = BonusPayment(
        farmer_id=farmer_id,
        factory_id=factory_id,
        policy_id=policy.id if policy else None,
        period_start=period_start,
        period_end=period_end,
        bonus_price_per_kg=Decimal(str(bonus_price_per_kg)),
        total_kilos=Decimal(str(round(total_kilos, 2))),
        total_bonus=Decimal(str(round(total_bonus, 2))),
        status="pending",
        notes=notes,
    )
    db.add(bonus)
    await db.commit()
    await db.refresh(bonus)

    factory_name = None
    if policy:
        factory = await db.get(Factory, policy.factory_id)
        factory_name = factory.name if factory else None
    return _serialize(bonus, factory_name)


async def list_bonuses(
    db: AsyncSession,
    farmer_id: UUID,
    factory_id: Optional[UUID] = None,
    status: Optional[str] = None,
) -> list[dict]:
    conditions = [
        BonusPayment.farmer_id == farmer_id,
        BonusPayment.is_active == True,
    ]
    if factory_id:
        conditions.append(BonusPayment.factory_id == factory_id)
    if status:
        conditions.append(BonusPayment.status == status)

    res = await db.execute(
        select(BonusPayment, Factory)
        .join(Factory, BonusPayment.factory_id == Factory.id)
        .where(and_(*conditions))
        .order_by(BonusPayment.period_start.desc())
    )
    return [_serialize(b, f.name) for b, f in res.all()]


async def confirm_bonus(db: AsyncSession, farmer_id: UUID, bonus_id: UUID) -> dict | None:
    res = await db.execute(
        select(BonusPayment, Factory)
        .join(Factory, BonusPayment.factory_id == Factory.id)
        .where(BonusPayment.id == bonus_id, BonusPayment.farmer_id == farmer_id)
    )
    row = res.one_or_none()
    if not row:
        return None
    bonus, factory = row
    bonus.status = "confirmed"  # type: ignore[assignment]
    bonus.confirmed_at = datetime.now(timezone.utc)  # type: ignore[assignment]
    await db.commit()
    await db.refresh(bonus)
    return _serialize(bonus, factory.name)


async def delete_bonus(db: AsyncSession, farmer_id: UUID, bonus_id: UUID) -> bool:
    res = await db.execute(
        select(BonusPayment).where(
            BonusPayment.id == bonus_id,
            BonusPayment.farmer_id == farmer_id,
        )
    )
    bonus = res.scalar_one_or_none()
    if not bonus:
        return False
    bonus.is_active = False  # type: ignore[assignment]
    await db.commit()
    return True


async def get_bonus_summary(
    db: AsyncSession,
    farmer_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    """Totals by factory and status — used in income stream."""
    base_conds = [BonusPayment.farmer_id == farmer_id, BonusPayment.is_active == True]
    if start_date:
        base_conds.append(BonusPayment.period_end >= start_date)
    if end_date:
        base_conds.append(BonusPayment.period_end <= end_date)

    # Confirmed bonus total
    confirmed_res = await db.execute(
        select(func.sum(BonusPayment.total_bonus)).where(
            *base_conds, BonusPayment.status == "confirmed",
        )
    )
    total_confirmed = float(confirmed_res.scalar() or 0)

    # Pending bonus total
    pending_res = await db.execute(
        select(func.sum(BonusPayment.total_bonus)).where(
            *base_conds, BonusPayment.status == "pending",
        )
    )
    total_pending = float(pending_res.scalar() or 0)

    # Per factory breakdown (confirmed only)
    fac_res = await db.execute(
        select(Factory.name, func.sum(BonusPayment.total_bonus).label("total"),
               func.sum(BonusPayment.total_kilos).label("kilos"))
        .join(BonusPayment, BonusPayment.factory_id == Factory.id)
        .where(*base_conds, BonusPayment.status == "confirmed")
        .group_by(Factory.name)
        .order_by(Factory.name)
    )
    by_factory = [
        {"factory": r.name, "total_bonus": float(r.total), "total_kilos": float(r.kilos)}
        for r in fac_res.all()
    ]

    return {
        "total_confirmed_bonus": total_confirmed,
        "total_pending_bonus": total_pending,
        "by_factory": by_factory,
    }


def _serialize(bonus: BonusPayment, factory_name: str | None) -> dict:
    return {
        "id": str(bonus.id),
        "factory_id": str(bonus.factory_id),
        "factory_name": factory_name or "",
        "policy_id": str(bonus.policy_id) if bonus.policy_id else None,
        "period_start": str(bonus.period_start),
        "period_end": str(bonus.period_end),
        "bonus_price_per_kg": float(bonus.bonus_price_per_kg),
        "total_kilos": float(bonus.total_kilos),
        "total_bonus": float(bonus.total_bonus),
        "status": bonus.status,
        "notes": bonus.notes,
        "confirmed_at": bonus.confirmed_at.isoformat() if bonus.confirmed_at else None,
    }
