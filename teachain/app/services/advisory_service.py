"""Advisory service — fertilizer timing, pruning recommendations, active advisories."""
from uuid import UUID
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.field import Field
from app.models.pruning import PruningRecord
from app.models.inventory import InputAllocation
from app.models.forecast import AdvisoryLog
from app.services.fertilizer_service import get_impact, get_type_comparison

MONTH_NAMES = [
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]


async def generate_fertilizer_advisory(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
) -> dict:
    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return {"error": "Field not found"}

    impacts = await get_impact(db, farmer_id, field_id)
    type_comp = await get_type_comparison(db, farmer_id, field_id)

    # Best fertilizer type by efficiency
    recommended_type = None
    recommended_n_per_acre = None
    type_summary = None
    if type_comp:
        best = type_comp[0]  # sorted by efficiency descending
        recommended_type = best["fertilizer_type"]
        recommended_n_per_acre = best.get("avg_n_per_acre")
        if len(type_comp) >= 2:
            second = type_comp[1]
            type_summary = (
                f"{best['fertilizer_type']} averages "
                f"{best['avg_kg_change_per_acre']:.1f} kg/acre gain vs "
                f"{second['fertilizer_type']} averages "
                f"{second['avg_kg_change_per_acre']:.1f} kg/acre gain on {field.name}"
            )

    # Pruning phase note
    pruning_note = None
    phase = field.pruning_phase or "mature"
    if phase in ("active_pruning", "zero_yield"):
        pruning_note = (
            f"Field is in '{phase}' phase. Wait until tipping (first new shoots "
            f"appear after pruning) before applying fertilizer."
        )

    # Best calendar month from impact history
    monthly_changes: dict[int, list[float]] = {}
    for ev in impacts:
        m = int(ev["allocation_date"][5:7])
        monthly_changes.setdefault(m, []).append(ev["kg_change_per_acre"])

    scored = {m: ch for m, ch in monthly_changes.items() if len(ch) >= 2}
    today = date.today()
    valid_until = today + timedelta(days=90)

    if not scored:
        message = (
            f"Not enough fertilizer history on {field.name} to recommend a month. "
            f"Record at least 2 applications per month to unlock timing advice."
        )
        confidence = 0.0
    else:
        best_month = max(scored, key=lambda m: sum(scored[m]) / len(scored[m]))
        avg_change = sum(scored[best_month]) / len(scored[best_month])
        n = len(scored[best_month])
        confidence = min(n / 5, 1.0)
        month_name = MONTH_NAMES[best_month]
        message = (
            f"Based on {n} past applications, {month_name} shows an average yield gain of "
            f"{avg_change:.1f} kg/acre on {field.name}."
        )
        if recommended_type:
            message += f" Best performing fertilizer: {recommended_type}."

    advisory = AdvisoryLog(
        farmer_id=farmer_id,
        field_id=field_id,
        advisory_type="fertilizer_window",
        message=message,
        confidence=Decimal(str(round(confidence, 2))),
        valid_from=today,
        valid_until=valid_until,
    )
    db.add(advisory)
    await db.commit()
    await db.refresh(advisory)

    return {
        "id": str(advisory.id),
        "advisory_type": advisory.advisory_type,
        "message": advisory.message,
        "confidence": float(advisory.confidence),
        "valid_from": str(advisory.valid_from),
        "valid_until": str(advisory.valid_until),
        "recommended_type": recommended_type,
        "recommended_n_per_acre": recommended_n_per_acre,
        "type_comparison_summary": type_summary,
        "pruning_phase_note": pruning_note,
        "current_phase": phase,
    }


async def generate_pruning_advisory(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
) -> dict:
    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return {"error": "Field not found"}

    pruning_res = await db.execute(
        select(PruningRecord).where(
            PruningRecord.field_id == field_id,
            PruningRecord.farmer_id == farmer_id,
            PruningRecord.is_active == True,
        ).order_by(PruningRecord.date)
    )
    prunings = pruning_res.scalars().all()

    current_phase = field.pruning_phase or "mature"
    today = date.today()

    # Typical cycle length from history
    typical_cycle_months = 36  # KTDA default
    if len(prunings) >= 2:
        gaps = []
        for i in range(1, len(prunings)):
            gap = (prunings[i].date.year - prunings[i-1].date.year) * 12 + \
                  (prunings[i].date.month - prunings[i-1].date.month)
            gaps.append(gap)
        typical_cycle_months = round(sum(gaps) / len(gaps))

    # Months since last pruning
    months_since_prune = None
    if prunings:
        last = prunings[-1]
        months_since_prune = (today.year - last.date.year) * 12 + (today.month - last.date.month)

    # Yield vs peak computation (last 3m avg vs post-recovery peak)
    yield_vs_peak_pct = None
    decline_rate = None
    if prunings:
        last = prunings[-1]
        prune_end = last.prune_end_date or last.date
        # Post-recovery peak: max monthly kg since 6 months after last pruning
        peak_start = date(
            prune_end.year + (prune_end.month + 5) // 12,
            ((prune_end.month + 5) % 12) + 1, 1
        )
        peak_res = await db.execute(
            select(func.max(
                select(func.sum(
                    # sub-query not ideal in async ORM, use simpler approach
                    None
                ))
            ))
        )
        # Simpler: get all monthly totals since peak_start
        from app.models.delivery import Delivery, DeliveryAllocation
        from sqlalchemy import text
        monthly_res = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(DeliveryAllocation.kilos).label("kg"),
            )
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                DeliveryAllocation.field_id == field_id,
                Delivery.is_active == True,
                Delivery.date >= peak_start,
            )
            .group_by(text("1")).order_by(text("1"))
        )
        monthly_rows = monthly_res.all()
        if monthly_rows:
            kg_vals = [float(r.kg) for r in monthly_rows]
            peak_kg = max(kg_vals)
            recent_avg = sum(kg_vals[-3:]) / min(3, len(kg_vals))
            if peak_kg > 0:
                yield_vs_peak_pct = round(recent_avg / peak_kg * 100, 1)
            # Simple decline rate: slope of last 6 months
            if len(kg_vals) >= 6:
                x = list(range(len(kg_vals[-6:])))
                y = kg_vals[-6:]
                n = len(x)
                slope = (n * sum(xi * yi for xi, yi in zip(x, y)) - sum(x) * sum(y)) / \
                        (n * sum(xi**2 for xi in x) - sum(x)**2 + 1e-9)
                decline_rate = round(slope, 2)

    # Urgency
    urgency = "no_action"
    if yield_vs_peak_pct is not None:
        if yield_vs_peak_pct < 75:
            urgency = "recommended_now"
        elif yield_vs_peak_pct < 85 and (decline_rate or 0) < 0:
            urgency = "plan_soon"
    if months_since_prune and months_since_prune > typical_cycle_months * 1.2:
        urgency = "overdue" if urgency == "no_action" else urgency

    # Best prune window from history
    monthly_recoveries: dict[int, list[int]] = {}
    for i, pr in enumerate(prunings):
        m = pr.date.month
        if i + 1 < len(prunings):
            gap = (prunings[i+1].date.year - pr.date.year) * 12 + \
                  (prunings[i+1].date.month - pr.date.month)
        else:
            gap = months_since_prune or 24
        monthly_recoveries.setdefault(m, []).append(min(gap, 24))

    scored_months = {m: v for m, v in monthly_recoveries.items() if len(v) >= 2}

    # Message
    if urgency == "recommended_now":
        message = (f"Yield has dropped to {yield_vs_peak_pct:.0f}% of peak on {field.name}. "
                   f"Pruning is recommended soon.")
    elif urgency == "plan_soon":
        message = (f"Yield is at {yield_vs_peak_pct:.0f}% of peak and declining on {field.name}. "
                   f"Plan pruning within the next few months.")
    elif urgency == "overdue":
        message = (f"It has been {months_since_prune} months since last pruning on {field.name} "
                   f"(typical cycle: {typical_cycle_months} months). Consider pruning soon.")
    else:
        remaining = max(0, typical_cycle_months - (months_since_prune or 0))
        message = (f"{field.name} is performing well. Next pruning expected in approximately "
                   f"{remaining} months based on your typical {typical_cycle_months}-month cycle.")

    valid_until = today + timedelta(days=90)
    confidence = min(len(prunings) * 0.2, 0.9)

    advisory = AdvisoryLog(
        farmer_id=farmer_id,
        field_id=field_id,
        advisory_type="prune_window",
        message=message,
        confidence=Decimal(str(round(confidence, 2))),
        valid_from=today,
        valid_until=valid_until,
    )
    db.add(advisory)
    await db.commit()
    await db.refresh(advisory)

    return {
        "id": str(advisory.id),
        "advisory_type": advisory.advisory_type,
        "message": advisory.message,
        "confidence": float(advisory.confidence),
        "valid_from": str(advisory.valid_from),
        "valid_until": str(advisory.valid_until),
        "current_phase": current_phase,
        "yield_vs_peak_pct": yield_vs_peak_pct,
        "typical_cycle_months": typical_cycle_months,
        "months_since_last_prune": months_since_prune,
        "decline_rate_kg_per_month": decline_rate if (decline_rate or 0) < 0 else 0,
        "urgency": urgency,
    }
