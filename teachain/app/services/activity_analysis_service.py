"""Deep activity-production-weather analysis.

Provides three analytical functions for the production report:
  fertilizer_full_analysis  — application-to-application yield curves + type comparison
  pruning_full_analysis     — recovery curves with rainfall, cycle comparison, frequency
  weather_production_overlay — monthly deviation overlay, dry-spell impact, per-field correlation
"""
import calendar
from uuid import UUID
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.field import Field
from app.models.inventory import Inventory, InputAllocation
from app.models.pruning import PruningRecord
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.weather import WeatherData

MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
HIST_RAINFALL = {
    1: 50, 2: 60, 3: 120, 4: 250, 5: 200, 6: 40,
    7: 20, 8: 25, 9: 30, 10: 80, 11: 180, 12: 100,
}


# ── helpers ───────────────────────────────────────────────────────────────────

def _rainfall_context(mm: Optional[float]) -> str:
    if mm is None:
        return "unknown"
    return "adequate" if mm > 15 else "moderate" if mm >= 5 else "dry"


def _season(month: int) -> str:
    if month in (3, 4, 5):   return "long rains"
    if month in (6, 7, 8, 9): return "dry season"
    if month in (10, 11, 12): return "short rains"
    return "dry season start"


async def _field_weekly_delivery(
    db: AsyncSession,
    field_id: UUID,
    acreage: float,
    start: date,
    end: date,
) -> dict[int, float]:
    """Return kg/acre per 7-day bucket (key = week offset from start)."""
    res = await db.execute(
        select(Delivery.date, func.sum(DeliveryAllocation.kilos).label("kg"))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field_id,
            Delivery.is_active == True,
            Delivery.date >= start,
            Delivery.date <= end,
        )
        .group_by(Delivery.date)
        .order_by(Delivery.date)
    )
    weekly: dict[int, float] = {}
    ac = max(acreage, 0.01)
    for r in res.all():
        w = (r.date - start).days // 7
        weekly[w] = weekly.get(w, 0.0) + float(r.kg) / ac
    return weekly


async def _monthly_rainfall_actual(
    db: AsyncSession,
    month_key: str,           # "YYYY-MM"
    region: str = "nandi_highlands",
) -> Optional[float]:
    yr, mo = int(month_key[:4]), int(month_key[5:7])
    last = calendar.monthrange(yr, mo)[1]
    s, e = date(yr, mo, 1), date(yr, mo, last)
    res = await db.execute(
        select(func.sum(WeatherData.rainfall_mm))
        .where(WeatherData.region == region, WeatherData.date >= s, WeatherData.date <= e)
    )
    val = res.scalar()
    return float(val) if val is not None else None


# ══════════════════════════════════════════════════════════════════════════════
# 1. FERTILIZER FULL ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════

async def fertilizer_full_analysis(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    start_date: date,
    end_date: date,
) -> dict:
    """Application-to-application yield curves + type comparison + weather interaction."""
    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return {"error": "Field not found"}

    acreage = float(field.acreage) if field.acreage else 1.0

    # All fertilizer allocations on this field (no date filter — need full timeline for next-app logic)
    alloc_res = await db.execute(
        select(InputAllocation, Inventory)
        .join(Inventory, InputAllocation.inventory_id == Inventory.id)
        .where(
            InputAllocation.field_id == field_id,
            InputAllocation.activity_type == "fertilizer",
        )
        .order_by(InputAllocation.date)
    )
    rows = alloc_res.all()
    if not rows:
        return {
            "summary": {"total_applications": 0},
            "application_to_application_curves": [],
            "type_comparison": {"types": [], "insight": "No fertilizer applications recorded for this field."},
            "weather_interaction": None,
        }

    allocations = [(r[0], r[1]) for r in rows]  # (InputAllocation, Inventory)
    events = []

    for i, (alloc, inv) in enumerate(allocations):
        # Only analyse allocations that fall within the report period
        if alloc.date < start_date or alloc.date > end_date:
            continue

        alloc_date = alloc.date
        next_alloc_date = allocations[i + 1][0].date if i + 1 < len(allocations) else None
        curve_end = min(
            next_alloc_date - timedelta(days=1) if next_alloc_date else alloc_date + timedelta(weeks=24),
            alloc_date + timedelta(weeks=24),
        )
        num_weeks = max(1, (curve_end - alloc_date).days // 7 + 1)

        weekly_map = await _field_weekly_delivery(db, field.id, acreage, alloc_date, curve_end)

        # Pre-application baseline (60 days before)
        pre_map = await _field_weekly_delivery(
            db, field.id, acreage,
            alloc_date - timedelta(days=60), alloc_date - timedelta(days=1),
        )
        pre_kg = sum(pre_map.values()) / max(len(pre_map), 1) if pre_map else 0.0

        # Build weekly curve
        weekly_curve = []
        peak_kg = pre_kg
        peak_week = 0
        for w in range(num_weeks):
            kg = weekly_map.get(w, 0.0)
            point: dict = {"week": w, "kg_per_acre": round(kg, 2)}
            if w == 0:
                point["label"] = "application"
            weekly_curve.append(point)
            if kg > peak_kg:
                peak_kg = kg
                peak_week = w

        if peak_week > 0 and peak_week < len(weekly_curve):
            weekly_curve[peak_week]["label"] = "peak_response"
        if next_alloc_date and len(weekly_curve) > 0:
            weekly_curve[-1]["label"] = "next_application"

        # Weeks effect lasted = last week still > 105% of pre_kg
        weeks_lasted = 0
        for w in range(len(weekly_curve) - 1, -1, -1):
            if weekly_curve[w]["kg_per_acre"] > pre_kg * 1.05:
                weeks_lasted = w
                break

        rainfall_val = float(alloc.rainfall_7d_after) if alloc.rainfall_7d_after is not None else None

        events.append({
            "application_date": str(alloc_date),
            "next_application_date": str(next_alloc_date) if next_alloc_date else None,
            "fertilizer_type": inv.item_name,
            "fertilizer_formulation": inv.fertilizer_formulation,
            "field_name": field.name,
            "field_id": str(field.id),
            "n_per_acre": float(alloc.n_per_acre) if alloc.n_per_acre is not None else None,
            "quantity_kg": float(alloc.quantity),
            "rainfall_7d_after_mm": rainfall_val,
            "rainfall_context": _rainfall_context(rainfall_val),
            "pre_yield_kg_per_acre": round(pre_kg, 2),
            "weekly_yield_curve": weekly_curve,
            "peak_effect_kg": round(peak_kg - pre_kg, 2),
            "weeks_to_peak": peak_week,
            "weeks_effect_lasted": weeks_lasted,
            "effect_still_active_at_next_application": bool(
                next_alloc_date and peak_kg > pre_kg * 1.05
            ),
        })

    if not events:
        return {
            "summary": {"total_applications": 0},
            "application_to_application_curves": [],
            "type_comparison": {"types": [], "insight": "No fertilizer applications in this date range."},
            "weather_interaction": None,
        }

    # ── Type comparison ───────────────────────────────────────────────────────
    type_groups: dict[str, list] = {}
    for ev in events:
        key = ev["fertilizer_formulation"] or ev["fertilizer_type"] or "Unknown"
        type_groups.setdefault(key, []).append(ev)

    type_list = []
    for ftype, evs in type_groups.items():
        gains     = [ev["peak_effect_kg"] for ev in evs]
        n_vals    = [ev["n_per_acre"] for ev in evs if ev.get("n_per_acre")]
        rain_vals = [ev["rainfall_7d_after_mm"] for ev in evs if ev.get("rainfall_7d_after_mm") is not None]
        avg_gain  = sum(gains) / len(gains)
        avg_n     = sum(n_vals) / len(n_vals) if n_vals else None
        efficiency = avg_gain / avg_n if avg_n else None

        month_gains: dict[int, list] = {}
        for ev in evs:
            mo = int(ev["application_date"][5:7])
            month_gains.setdefault(mo, []).append(ev["peak_effect_kg"])
        best_m  = max(month_gains, key=lambda m: sum(month_gains[m]) / len(month_gains[m])) if month_gains else None
        worst_m = min(month_gains, key=lambda m: sum(month_gains[m]) / len(month_gains[m])) if len(month_gains) > 1 else None

        type_list.append({
            "fertilizer_type":         ftype,
            "event_count":             len(evs),
            "avg_kg_gain_per_acre":    round(avg_gain, 2),
            "avg_n_per_acre":          round(avg_n, 2) if avg_n is not None else None,
            "efficiency_kg_per_kg_n":  round(efficiency, 2) if efficiency is not None else None,
            "avg_rainfall_at_application": round(sum(rain_vals) / len(rain_vals), 1) if rain_vals else None,
            "best_month":  MONTH_NAMES[best_m - 1]  if best_m  is not None else None,
            "worst_month": MONTH_NAMES[worst_m - 1] if worst_m is not None else None,
        })

    type_list.sort(key=lambda x: x["efficiency_kg_per_kg_n"] or 0, reverse=True)

    tc_insight = ""
    if len(type_list) >= 2:
        best_t  = type_list[0]
        worst_t = type_list[-1]
        if best_t["efficiency_kg_per_kg_n"] and worst_t["efficiency_kg_per_kg_n"]:
            ratio = best_t["efficiency_kg_per_kg_n"] / max(worst_t["efficiency_kg_per_kg_n"], 0.01)
            tc_insight = (
                f"{best_t['fertilizer_type']} is {ratio:.1f}x more efficient than "
                f"{worst_t['fertilizer_type']} per kg of nitrogen on {field.name}. "
                f"Rainfall context at application may explain part of the difference."
            )
    elif type_list:
        t = type_list[0]
        tc_insight = (
            f"Only {t['fertilizer_type']} used — {t['event_count']} applications, "
            f"avg +{t['avg_kg_gain_per_acre']} kg/acre yield gain."
        )

    # ── Weather interaction ───────────────────────────────────────────────────
    adequate = [ev for ev in events if ev["rainfall_context"] == "adequate"]
    dry      = [ev for ev in events if ev["rainfall_context"] == "dry"]

    weather_interaction = None
    if adequate and dry:
        avg_adeq = sum(ev["peak_effect_kg"] for ev in adequate) / len(adequate)
        avg_dry  = sum(ev["peak_effect_kg"] for ev in dry) / len(dry)
        multiplier = avg_adeq / max(avg_dry, 0.01)
        avg_adeq_rain = sum(ev["rainfall_7d_after_mm"] for ev in adequate if ev["rainfall_7d_after_mm"] is not None)
        avg_dry_rain  = sum(ev["rainfall_7d_after_mm"] for ev in dry      if ev["rainfall_7d_after_mm"] is not None)
        weather_interaction = {
            "applications_with_adequate_rain": {
                "count":         len(adequate),
                "avg_kg_gain":   round(avg_adeq, 2),
                "avg_rainfall_7d": round(avg_adeq_rain / max(len(adequate), 1), 1),
            },
            "applications_with_dry_conditions": {
                "count":         len(dry),
                "avg_kg_gain":   round(avg_dry, 2),
                "avg_rainfall_7d": round(avg_dry_rain / max(len(dry), 1), 1),
            },
            "rain_multiplier": round(multiplier, 2),
            "insight": (
                f"Fertilizer with adequate rainfall (>15 mm in 7 days) produced "
                f"{multiplier:.1f}x the yield gain compared to dry-condition applications."
            ),
        }

    # ── Summary ───────────────────────────────────────────────────────────────
    all_gains = [ev["peak_effect_kg"] for ev in events]
    n_vals_all = [ev["n_per_acre"] for ev in events if ev.get("n_per_acre")]
    month_gains_all: dict[int, list] = {}
    for ev in events:
        mo = int(ev["application_date"][5:7])
        month_gains_all.setdefault(mo, []).append(ev["peak_effect_kg"])
    best_month_all = max(
        month_gains_all,
        key=lambda m: sum(month_gains_all[m]) / len(month_gains_all[m]),
    ) if month_gains_all else None
    best_type = type_list[0]["fertilizer_type"] if type_list else None

    return {
        "summary": {
            "total_applications":        len(events),
            "total_n_applied_kg":        round(sum(n_vals_all), 2) if n_vals_all else None,
            "avg_kg_gain_per_application": round(sum(all_gains) / len(all_gains), 2) if all_gains else 0,
            "best_performing_type":      best_type,
            "best_performing_month":     MONTH_NAMES[best_month_all - 1] if best_month_all is not None else None,
        },
        "application_to_application_curves": events,
        "type_comparison": {
            "types":   type_list,
            "insight": tc_insight,
        },
        "weather_interaction": weather_interaction,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 2. PRUNING FULL ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════

async def pruning_full_analysis(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    region: str = "nandi_highlands",
) -> dict:
    """Recovery curves with rainfall, cycle-vs-cycle comparison, frequency analysis."""
    from app.services.pruning_service import get_recovery_curve

    field_res = await db.execute(
        select(Field).where(Field.id == field_id, Field.farmer_id == farmer_id, Field.is_active == True)
    )
    field = field_res.scalar_one_or_none()
    if not field:
        return {"error": "Field not found"}

    pr_res = await db.execute(
        select(PruningRecord).where(
            PruningRecord.field_id == field_id,
            PruningRecord.farmer_id == farmer_id,
            PruningRecord.is_active == True,
        ).order_by(PruningRecord.date)
    )
    records = pr_res.scalars().all()

    today = date.today()
    in_recovery = False
    if records:
        last_end = records[-1].prune_end_date or records[-1].date
        in_recovery = (today - last_end).days // 30 < 12

    pruning_cycles = []

    for idx, pr in enumerate(records):
        curve = await get_recovery_curve(db, pr.id)

        # Enrich monthly curve with rainfall
        enriched_curve = []
        for pt in curve.get("monthly_curve", []):
            actual_rain = await _monthly_rainfall_actual(db, pt["month"], region)
            hist_rain   = HIST_RAINFALL.get(int(pt["month"][5:7]), 50)
            enriched_curve.append({
                **pt,
                "rainfall_mm":          round(actual_rain, 1) if actual_rain is not None else None,
                "hist_avg_rainfall_mm": hist_rain,
                "rainfall_vs_avg_pct":  round((actual_rain - hist_rain) / hist_rain * 100, 1) if actual_rain is not None else None,
            })

        # Months to 90% recovery
        months_to_90 = None
        for j, pt in enumerate(enriched_curve):
            if pt.get("recovery_pct") and pt["recovery_pct"] >= 90:
                months_to_90 = j + 1
                break

        # Weather during recovery
        rain_vals = [pt["rainfall_mm"] for pt in enriched_curve if pt.get("rainfall_mm") is not None]
        total_rain   = sum(rain_vals) if rain_vals else None
        hist_total   = sum(HIST_RAINFALL.get(int(pt["month"][5:7]), 50) for pt in enriched_curve)
        if total_rain is not None and hist_total:
            if total_rain > hist_total * 1.1:
                rain_label   = "above"
                rain_insight = "Recovery coincided with above-average rainfall — favourable for regrowth."
            elif total_rain < hist_total * 0.9:
                rain_label   = "below"
                rain_insight = "Recovery occurred during below-average rainfall — dry conditions may have slowed regrowth."
            else:
                rain_label   = "normal"
                rain_insight = "Recovery occurred under normal rainfall conditions."
        else:
            rain_label   = "unknown"
            rain_insight = "Rainfall data unavailable for recovery period."

        # Comparison to previous pruning on same field
        comparison = None
        if idx > 0:
            prev_pr    = records[idx - 1]
            prev_curve = await get_recovery_curve(db, prev_pr.id)
            prev_months_to_90 = None
            for j, pt in enumerate(prev_curve.get("monthly_curve", [])):
                if pt.get("recovery_pct") and pt["recovery_pct"] >= 90:
                    prev_months_to_90 = j + 1
                    break

            prune_month      = int(str(pr.prune_start_date or pr.date)[5:7])
            prev_prune_month = int(str(prev_pr.prune_start_date or prev_pr.date)[5:7])

            if months_to_90 is not None and prev_months_to_90 is not None:
                diff = prev_months_to_90 - months_to_90
                if diff > 0:
                    diff_text = f"This pruning recovered {abs(diff)} month(s) faster than the {prev_pr.date.year} pruning."
                elif diff < 0:
                    diff_text = f"This pruning took {abs(diff)} month(s) longer to recover than the {prev_pr.date.year} pruning."
                else:
                    diff_text = f"Recovery speed similar to the {prev_pr.date.year} pruning."
            else:
                diff      = None
                diff_text = "Recovery comparison unavailable — insufficient data."

            comparison = {
                "previous_pruning_date":        str(prev_pr.date),
                "previous_months_to_recovery":  prev_months_to_90,
                "previous_season":              _season(prev_prune_month),
                "current_season":               _season(int(str(pr.prune_start_date or pr.date)[5:7])),
                "months_faster_or_slower":      diff,
                "insight":                      diff_text,
            }

        months_since = (today - (pr.prune_end_date or pr.date)).days // 30
        last_pt      = enriched_curve[-1] if enriched_curve else {}
        cum_lost     = last_pt.get("cumulative_kg_lost")

        pruning_cycles.append({
            "pruning_id":                   str(pr.id),
            "field_name":                   field.name,
            "field_id":                     str(field.id),
            "prune_date":                   str(pr.date),
            "prune_start_date":             str(pr.prune_start_date) if pr.prune_start_date else None,
            "prune_end_date":               str(pr.prune_end_date)   if pr.prune_end_date   else None,
            "cost":                         float(pr.cost) if pr.cost is not None else None,
            "pre_pruning_baseline_kg_per_acre": curve.get("pre_baseline_kg_per_acre"),
            "zero_yield_weeks":             curve.get("zero_yield_weeks"),
            "first_pluck_date":             curve.get("first_post_pruning_delivery"),
            "area_reduction_during_pruning": curve.get("plucking_area_reduction", []),
            "monthly_recovery_curve":       enriched_curve,
            "months_to_90pct_recovery":     months_to_90,
            "cumulative_kg_lost":           cum_lost,
            "months_since_prune":           months_since,
            "yield_vs_peak_pct":            last_pt.get("recovery_pct"),
            "weather_during_recovery": {
                "total_rainfall_mm":       round(total_rain, 1) if total_rain is not None else None,
                "hist_avg_rainfall_mm":    hist_total,
                "above_or_below_average":  rain_label,
                "insight":                 rain_insight,
            },
            "comparison_to_previous_pruning": comparison,
        })

    # ── Cycle-length + frequency analysis ────────────────────────────────────
    cycle_lengths = []
    for i in range(1, len(records)):
        gap = (records[i].date - records[i - 1].date).days // 30
        cycle_lengths.append(gap)
    avg_cycle = round(sum(cycle_lengths) / len(cycle_lengths), 0) if cycle_lengths else None

    frequency_rec = None
    if avg_cycle:
        frequency_rec = (
            f"Average pruning cycle on {field.name}: {int(avg_cycle)} months. "
            f"Kenya tea advisory recommends 36–48 months between pruning events. "
            f"{'Your cycle is within the recommended range.' if 36 <= avg_cycle <= 48 else 'Consider adjusting your pruning schedule.'}"
        )

    urgency_entry = None
    if records:
        last_pr     = records[-1]
        months_since = (today - (last_pr.prune_end_date or last_pr.date)).days // 30
        last_cycle  = pruning_cycles[-1] if pruning_cycles else {}
        yvp         = last_cycle.get("yield_vs_peak_pct")
        if months_since > 30:
            urgency_entry = {
                "field_name":         field.name,
                "months_since_prune": months_since,
                "yield_vs_peak_pct":  yvp,
                "urgency":            "plan_soon" if months_since > 36 else "monitor",
            }

    all_m90  = [c["months_to_90pct_recovery"] for c in pruning_cycles if c.get("months_to_90pct_recovery")]
    all_lost = [c["cumulative_kg_lost"]        for c in pruning_cycles if c.get("cumulative_kg_lost")]

    return {
        "summary": {
            "total_pruning_events":         len(pruning_cycles),
            "field_currently_in_recovery":  in_recovery,
            "avg_months_to_recovery":       round(sum(all_m90) / len(all_m90), 1) if all_m90 else None,
            "avg_cumulative_kg_lost":       round(sum(all_lost) / len(all_lost), 1) if all_lost else None,
        },
        "pruning_cycles": pruning_cycles,
        "pruning_frequency_analysis": {
            "avg_cycle_length_months":      avg_cycle,
            "recommendation":               frequency_rec,
            "field_urgency":                urgency_entry,
        },
    }


# ══════════════════════════════════════════════════════════════════════════════
# 3. WEATHER PRODUCTION OVERLAY
# ══════════════════════════════════════════════════════════════════════════════

async def weather_production_overlay(
    db: AsyncSession,
    farmer_id: UUID,
    start_date: date,
    end_date: date,
    region: str = "nandi_highlands",
) -> dict:
    """Month-by-month rainfall vs production deviation, dry-spell impact, per-field correlation."""
    try:
        from scipy import stats as scipy_stats
    except ImportError:
        return {"error": "scipy not available"}

    # ── Actual monthly rainfall ───────────────────────────────────────────────
    rain_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), WeatherData.date).label("m"),
            func.sum(WeatherData.rainfall_mm).label("mm"),
        )
        .where(WeatherData.region == region, WeatherData.date >= start_date, WeatherData.date <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )
    rain_map: dict[str, float] = {str(r.m)[:7]: float(r.mm) for r in rain_res}

    # ── Actual monthly farm kg ────────────────────────────────────────────────
    kg_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("m"),
            func.sum(Delivery.total_kilos).label("kg"),
        )
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
               Delivery.date >= start_date, Delivery.date <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )
    kg_map: dict[str, float] = {str(r.m)[:7]: float(r.kg) for r in kg_res}

    # ── Historical average kg by month-of-year (all available data) ───────────
    all_res = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("m"),
            func.sum(Delivery.total_kilos).label("kg"),
        )
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True)
        .group_by(text("1")).order_by(text("1"))
    )
    hist_by_mo: dict[int, list] = {}
    for r in all_res:
        mo = int(str(r.m)[5:7])
        hist_by_mo.setdefault(mo, []).append(float(r.kg))
    hist_kg_avg: dict[int, float] = {mo: sum(v) / len(v) for mo, v in hist_by_mo.items()}

    # ── Monthly overlay ───────────────────────────────────────────────────────
    all_months = sorted(set(rain_map) | set(kg_map))
    monthly_overlay = []
    dry_months: list[str] = []

    for mk in all_months:
        mo           = int(mk[5:7])
        hist_rain    = HIST_RAINFALL.get(mo, 50)
        actual_rain  = rain_map.get(mk)
        actual_kg    = kg_map.get(mk, 0.0)
        hist_kg      = hist_kg_avg.get(mo, actual_kg)

        rain_dev_pct = round((actual_rain - hist_rain) / hist_rain * 100, 1) if actual_rain is not None else None
        kg_dev_pct   = round((actual_kg - hist_kg) / hist_kg * 100, 1) if hist_kg else None

        if actual_rain is not None and actual_rain < hist_rain * 0.5:
            dry_months.append(mk)

        note = None
        if rain_dev_pct is not None and abs(rain_dev_pct) > 20:
            if rain_dev_pct > 0 and kg_dev_pct and kg_dev_pct > 10:
                note = f"Above-average rainfall (+{rain_dev_pct:.0f}%) boosted production (+{kg_dev_pct:.0f}%)."
            elif rain_dev_pct < 0 and kg_dev_pct and kg_dev_pct < -10:
                note = f"Below-average rainfall ({rain_dev_pct:.0f}%) reduced production ({kg_dev_pct:.0f}%)."

        monthly_overlay.append({
            "month":                    mk,
            "rainfall_mm":              round(actual_rain, 1) if actual_rain is not None else None,
            "historical_avg_rainfall_mm": hist_rain,
            "rainfall_deviation_pct":   rain_dev_pct,
            "total_kg":                 round(actual_kg, 1),
            "historical_avg_kg":        round(hist_kg, 1),
            "production_deviation_pct": kg_dev_pct,
            "note":                     note,
        })

    # ── Dry-spell impact ──────────────────────────────────────────────────────
    dry_spell_impact = None
    if dry_months:
        drops = [
            m["production_deviation_pct"]
            for m in monthly_overlay
            if m["month"] in dry_months and m["production_deviation_pct"] is not None
        ]
        avg_drop = round(sum(drops) / len(drops), 1) if drops else 0.0
        kg_lost  = sum(
            max(0.0, hist_kg_avg.get(int(mk[5:7]), kg_map.get(mk, 0)) - kg_map.get(mk, 0))
            for mk in dry_months
        )
        dry_spell_impact = {
            "dry_months_identified":    dry_months,
            "avg_production_drop_pct":  avg_drop,
            "total_kg_lost_vs_average": round(kg_lost, 1),
            "insight": (
                f"{', '.join(dry_months)} had rainfall below 50% of historical average, "
                f"reducing production by an estimated {kg_lost:.0f} kg vs historical norms."
            ),
        }

    # ── Overall correlation ───────────────────────────────────────────────────
    common = sorted(set(rain_map) & set(kg_map))
    overall_correlation = None
    if len(common) >= 3:
        rv = [rain_map[m] for m in common]
        kv = [kg_map[m]   for m in common]
        r, p = scipy_stats.pearsonr(rv, kv)
        strength  = "strong" if abs(r) > 0.7 else "moderate" if abs(r) > 0.4 else "weak"
        direction = "positive" if r > 0 else "negative"
        overall_correlation = {
            "pearson_r":   round(float(r), 4),
            "p_value":     round(float(p), 6),
            "significant": bool(p < 0.05),
            "strength":    strength,
            "interpretation": (
                f"{'Significant' if p < 0.05 else 'No significant'} {strength} {direction} "
                f"correlation (r = {r:.3f}, p = {p:.3f}). "
                f"{'Rainfall is a key driver of your production.' if p < 0.05 and abs(r) > 0.5 else 'More data or other factors may dominate.'}"
            ),
        }

    # ── Per-field correlation ─────────────────────────────────────────────────
    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()
    per_field_corr = []
    for fld in fields:
        fkg_res = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(DeliveryAllocation.kilos).label("kg"),
            )
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(
                DeliveryAllocation.field_id == fld.id,
                Delivery.is_active == True,
                Delivery.date >= start_date, Delivery.date <= end_date,
                Delivery.farmer_id == farmer_id,
            )
            .group_by(text("1")).order_by(text("1"))
        )
        fkg_map = {str(r.m)[:7]: float(r.kg) for r in fkg_res}
        fc = sorted(set(rain_map) & set(fkg_map))
        if len(fc) < 3:
            continue
        fr, fp = scipy_stats.pearsonr([rain_map[m] for m in fc], [fkg_map[m] for m in fc])
        fs = "strong" if abs(fr) > 0.7 else "moderate" if abs(fr) > 0.4 else "weak"
        per_field_corr.append({
            "field_name":     fld.name,
            "pearson_r":      round(float(fr), 3),
            "significant":    bool(fp < 0.05),
            "interpretation": fs,
        })

    # ── Current season context ────────────────────────────────────────────────
    today      = date.today()
    recent_mks = [mk for mk in rain_map if mk >= str(date(today.year, max(1, today.month - 3), 1))[:7]]
    season_ctx = None
    if recent_mks:
        r_act  = sum(rain_map[mk] for mk in recent_mks)
        r_hist = sum(HIST_RAINFALL.get(int(mk[5:7]), 50) for mk in recent_mks)
        dev_pct = (r_act - r_hist) / r_hist * 100 if r_hist else 0
        season_ctx = {
            "current_quarter_rainfall_vs_avg": f"{dev_pct:+.0f}% vs historical average",
            "expected_production_impact": (
                f"Expect ~{abs(dev_pct * 0.7):.0f}% {'lower' if dev_pct < 0 else 'higher'} "
                f"yield than historical this quarter if rainfall continues {'below' if dev_pct < 0 else 'above'} normal."
                if abs(dev_pct) > 10
                else "Rainfall near historical average — production likely to track historical norms."
            ),
        }

    return {
        "overall":               overall_correlation,
        "per_field_correlation": per_field_corr,
        "monthly_overlay":       monthly_overlay,
        "dry_spell_impact":      dry_spell_impact,
        "weather_adjusted_context": season_ctx,
    }
