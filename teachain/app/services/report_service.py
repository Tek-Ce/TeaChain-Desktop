"""Report service — aggregate reporting across all domains."""
from uuid import UUID
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.field import Field
from app.models.factory import Factory
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment
from app.models.expense import Expense
from app.models.inventory import InputAllocation
from app.models.pruning import PruningRecord
from app.models.forecast import AdvisoryLog, ForecastCache
from app.services.pruning_service import get_recovery_curve
from app.services.fertilizer_service import get_impact


async def harvest_summary(
    db: AsyncSession,
    farmer_id: UUID,
    start_date: date,
    end_date: date,
    field_id: Optional[UUID] = None,
    factory_id: Optional[UUID] = None,
) -> dict:
    conditions = [
        Delivery.farmer_id == farmer_id,
        Delivery.is_active == True,
        Delivery.date >= start_date,
        Delivery.date <= end_date,
    ]
    if factory_id:
        conditions.append(Delivery.factory_id == factory_id)
    if field_id:
        conditions.append(DeliveryAllocation.field_id == field_id)

    base_stmt = select(Delivery).where(and_(*conditions))
    if field_id:
        base_stmt = select(Delivery).join(
            DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id
        ).where(and_(*conditions))

    result = await db.execute(base_stmt.order_by(Delivery.date))
    deliveries = result.scalars().all()

    total_kg = sum(float(d.total_kilos) for d in deliveries)
    delivery_count = len(deliveries)

    # Daily series
    daily: dict[str, float] = {}
    for d in deliveries:
        key = str(d.date)
        daily[key] = daily.get(key, 0.0) + float(d.total_kilos)

    peak_day = max(daily, key=lambda k: daily[k]) if daily else None
    avg_daily_kg = round(total_kg / len(daily), 2) if daily else 0.0

    # Monthly series
    monthly: dict[str, float] = {}
    for d in deliveries:
        key = str(d.date)[:7]
        monthly[key] = monthly.get(key, 0.0) + float(d.total_kilos)

    # Per field
    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()
    per_field = []
    for f in fields:
        kg_res = await db.execute(
            select(func.sum(DeliveryAllocation.kilos))
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                DeliveryAllocation.field_id == f.id,
                Delivery.is_active == True,
                Delivery.farmer_id == farmer_id,
                Delivery.date >= start_date,
                Delivery.date <= end_date,
            )
        )
        field_kg = float(kg_res.scalar() or 0)
        acreage = float(f.acreage) if f.acreage else None
        per_field.append({
            "field_id": str(f.id),
            "field_name": f.name,
            "total_kg": field_kg,
            "acreage": acreage,
            "yield_per_acre": round(field_kg / acreage, 2) if acreage else None,
        })

    # Per factory
    factories_res = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer_id, Factory.is_active == True)
    )
    factories = factories_res.scalars().all()
    per_factory = []
    for fac in factories:
        fac_conditions = [
            Delivery.farmer_id == farmer_id,
            Delivery.is_active == True,
            Delivery.factory_id == fac.id,
            Delivery.date >= start_date,
            Delivery.date <= end_date,
        ]
        fac_kg_res = await db.execute(
            select(func.sum(Delivery.total_kilos)).where(and_(*fac_conditions))
        )
        fac_kg = float(fac_kg_res.scalar() or 0)
        per_factory.append({"factory_id": str(fac.id), "factory_name": fac.name, "total_kg": fac_kg})

    return {
        "total_kg": total_kg,
        "delivery_count": delivery_count,
        "avg_daily_kg": avg_daily_kg,
        "peak_day": peak_day,
        "daily_series": [{"date": k, "kg": v} for k, v in sorted(daily.items())],
        "monthly_series": [{"month": k, "kg": v} for k, v in sorted(monthly.items())],
        "per_field": per_field,
        "per_factory": per_factory,
    }


async def income_expense_report(
    db: AsyncSession,
    farmer_id: UUID,
    start_date: date,
    end_date: date,
) -> dict:
    # Income
    income_res = await db.execute(
        select(func.sum(Payment.net_pay), func.sum(Payment.gross_pay)).where(
            Payment.farmer_id == farmer_id,
            Payment.is_active == True,
            Payment.status == "confirmed",
            Payment.month >= start_date,
            Payment.month <= end_date,
        )
    )
    row = income_res.one()
    total_net = float(row[0] or 0)
    total_gross = float(row[1] or 0)
    total_deductions = total_gross - total_net

    # Expenses by category
    exp_conditions = [
        Expense.farmer_id == farmer_id,
        Expense.is_active == True,
        Expense.date >= start_date,
        Expense.date <= end_date,
    ]

    async def cat_sum(category: str) -> float:
        r = await db.execute(
            select(func.sum(Expense.amount)).where(*exp_conditions, Expense.category == category)
        )
        return float(r.scalar() or 0)

    wages = await cat_sum("wages")
    pruning = await cat_sum("pruning")
    other = await cat_sum("other")

    # Input costs
    inp_res = await db.execute(
        select(func.sum(InputAllocation.cost_attributed))
        .join(Field, InputAllocation.field_id == Field.id)
        .where(
            Field.farmer_id == farmer_id,
            InputAllocation.date >= start_date,
            InputAllocation.date <= end_date,
        )
    )
    input_costs = float(inp_res.scalar() or 0)

    total_expenses = wages + pruning + input_costs + other
    net_position = total_net - total_expenses

    return {
        "income": {
            "gross": total_gross,
            "net": total_net,
            "deductions": total_deductions,
        },
        "expenses": {
            "wages": wages,
            "pruning": pruning,
            "input_costs": input_costs,
            "other": other,
            "total": total_expenses,
        },
        "net_position": net_position,
    }


async def activity_impact_report(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    activity_type: str,
) -> dict:
    if activity_type == "fertilizer":
        impacts = await get_impact(db, farmer_id, field_id)
        return {"activity_type": "fertilizer", "events": impacts}

    elif activity_type == "pruning":
        pruning_res = await db.execute(
            select(PruningRecord).where(
                PruningRecord.field_id == field_id,
                PruningRecord.farmer_id == farmer_id,
                PruningRecord.is_active == True,
            ).order_by(PruningRecord.date)
        )
        prunings = pruning_res.scalars().all()
        events = []
        for pr in prunings:
            curve = await get_recovery_curve(db, pr.id)
            events.append({
                "pruning_id": str(pr.id),
                "date": str(pr.date),
                "cost": float(pr.cost) if pr.cost is not None else None,
                "recovery_curve": curve,
            })
        return {"activity_type": "pruning", "events": events}

    return {"error": f"Unknown activity_type: {activity_type}"}


async def comprehensive_report(
    db: AsyncSession,
    farmer_id: UUID,
    start_date: date,
    end_date: date,
) -> dict:
    harvest = await harvest_summary(db, farmer_id, start_date, end_date)
    income_expense = await income_expense_report(db, farmer_id, start_date, end_date)

    # Active advisories
    today = date.today()
    advisory_res = await db.execute(
        select(AdvisoryLog).where(
            AdvisoryLog.farmer_id == farmer_id,
            AdvisoryLog.valid_from <= today,
            AdvisoryLog.valid_until >= today,
        ).limit(5)
    )
    advisories = [
        {"type": a.advisory_type, "message": a.message, "confidence": float(a.confidence)}
        for a in advisory_res.scalars().all()
    ]

    # Latest forecasts
    forecast_res = await db.execute(
        select(ForecastCache)
        .where(ForecastCache.farmer_id == farmer_id)
        .order_by(ForecastCache.computed_at.desc())
        .limit(6)
    )
    forecasts = [
        {
            "field_id": str(f.field_id) if f.field_id else None,
            "type": f.forecast_type,
            "period_start": str(f.period_start),
            "predicted": float(f.predicted_value),
            "lower": float(f.confidence_lower),
            "upper": float(f.confidence_upper),
        }
        for f in forecast_res.scalars().all()
    ]

    return {
        "harvest_summary": harvest,
        "income_expense": income_expense,
        "advisories": advisories,
        "forecasts": forecasts,
    }
