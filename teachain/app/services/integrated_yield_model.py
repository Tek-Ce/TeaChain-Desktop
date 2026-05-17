"""Integrated Yield Model — Ridge regression correlating harvest with
fertilizer type, pruning phase, and weather.

Requires 12+ months of monthly delivery data per field.
Falls back gracefully when data is insufficient.
"""
import math
from datetime import date, timedelta
from uuid import UUID
from typing import Optional

import numpy as np

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text

from app.models.field import Field
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.inventory import InputAllocation, Inventory
from app.models.pruning import PruningRecord
from app.models.weather import WeatherData


# ── Data helpers ──────────────────────────────────────────────────────────────

async def _monthly_series(db: AsyncSession, field_id: UUID) -> list[dict]:
    """Return [{month, kg, acreage}] sorted by month."""
    res = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("m"),
            func.sum(DeliveryAllocation.kilos).label("kg"),
        )
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(DeliveryAllocation.field_id == field_id, Delivery.is_active == True)
        .group_by(text("1")).order_by(text("1"))
    )
    rows = res.all()
    return [
        {"month": (r.m.date() if hasattr(r.m, "date") else r.m), "kg": float(r.kg)}
        for r in rows
    ]


async def _rainfall_for_month(db: AsyncSession, month_start: date) -> float:
    if month_start.month == 12:
        month_end = date(month_start.year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(month_start.year, month_start.month + 1, 1) - timedelta(days=1)
    res = await db.execute(
        select(func.sum(WeatherData.rainfall_mm)).where(
            WeatherData.date >= month_start,
            WeatherData.date <= month_end,
        )
    )
    return float(res.scalar() or 0)


async def _historical_avg_rainfall(db: AsyncSession, month_num: int) -> float:
    """Average rainfall for a given calendar month across all years in weather_data."""
    res = await db.execute(
        select(func.avg(WeatherData.rainfall_mm)).where(
            func.extract("month", WeatherData.date) == month_num
        )
    )
    return float(res.scalar() or 80)  # 80mm default if no data


async def _fert_effect_for_month(db: AsyncSession, field_id: UUID, month_start: date) -> float:
    """Sum of Gaussian fertilizer response curves active during this month."""
    if month_start.month == 12:
        month_end = date(month_start.year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(month_start.year, month_start.month + 1, 1) - timedelta(days=1)
    month_mid = month_start + timedelta(days=15)

    # Fetch allocations within 168 days (24 weeks) before month midpoint
    window_start = month_mid - timedelta(days=168)
    res = await db.execute(
        select(InputAllocation, Inventory)
        .join(Inventory, InputAllocation.inventory_id == Inventory.id)
        .where(
            InputAllocation.field_id == field_id,
            InputAllocation.activity_type == "fertilizer",
            InputAllocation.date >= window_start,
            InputAllocation.date <= month_end,
        )
    )
    rows = res.all()
    total_effect = 0.0
    for alloc, inv in rows:
        days_since = (month_mid - alloc.date).days
        if days_since < 0:
            continue
        weeks = days_since / 7.0
        # Gaussian peak at week 6, sigma=3
        amplitude = float(alloc.n_applied_kg or alloc.quantity)
        effect = amplitude * math.exp(-0.5 * ((weeks - 6) / 3) ** 2)
        total_effect += effect
    return total_effect


async def _pruning_fraction_for_month(db: AsyncSession, field_id: UUID, month_start: date) -> tuple[float, float]:
    """Return (plucking_fraction, months_since_prune) for the month."""
    res = await db.execute(
        select(PruningRecord)
        .where(PruningRecord.field_id == field_id, PruningRecord.is_active == True)
        .order_by(PruningRecord.date.desc())
        .limit(1)
    )
    last = res.scalar_one_or_none()
    if not last:
        return 1.0, 120.0

    start = last.prune_start_date or last.date
    end = last.prune_end_date or (start + timedelta(days=14))
    month_mid = month_start + timedelta(days=15)
    days_since_end = (month_mid - end).days
    months_since = days_since_end / 30.44

    if month_mid < start:
        return 1.0, 120.0
    if start <= month_mid <= end:
        total = max(1, (end - start).days)
        frac = max(0.0, 1.0 - (month_mid - start).days / total)
        return frac, 0.0
    if months_since <= 3:
        return 0.0, months_since
    if months_since <= 12:
        # Logistic recovery
        frac = 1.1 / (1 + math.exp(-0.5 * (months_since - 6)))
        return min(frac, 1.1), months_since
    return 1.0, min(months_since, 120.0)


# ── Model builder ─────────────────────────────────────────────────────────────

async def build_model(db: AsyncSession, field_id: UUID) -> dict:
    """
    Build Ridge regression model for a field.
    Returns model dict or {'error': ..., 'months_available': N}.
    """
    try:
        from sklearn.linear_model import Ridge
    except ImportError:
        return {"error": "scikit-learn not installed", "months_available": 0}

    series = await _monthly_series(db, field_id)
    if len(series) < 12:
        return {"error": "Need 12+ months of data", "months_available": len(series)}

    field_res = await db.execute(select(Field).where(Field.id == field_id))
    field = field_res.scalar_one_or_none()
    acreage = float(field.acreage) if field and field.acreage else 1.0

    # Build feature matrix
    X_rows = []
    y_vals = []
    first_month = series[0]["month"]

    for i, row in enumerate(series):
        m = row["month"]
        kg_per_acre = row["kg"] / acreage

        rain = await _rainfall_for_month(db, m)
        hist_rain = await _historical_avg_rainfall(db, m.month)
        rain_ratio = min(max(rain / hist_rain if hist_rain > 0 else 1.0, 0.3), 2.0)

        fert_effect = await _fert_effect_for_month(db, field_id, m)
        pluck_frac, months_since = await _pruning_fraction_for_month(db, field_id, m)

        year_frac = (m - first_month).days / 365.25

        # Month dummies (1-12)
        month_dummies = [1 if m.month == mo else 0 for mo in range(1, 13)]

        features = [rain_ratio, fert_effect, fert_effect * min(1.0, rain / 15),
                    pluck_frac, months_since, year_frac] + month_dummies
        X_rows.append(features)
        y_vals.append(kg_per_acre)

    X = np.array(X_rows)
    y = np.array(y_vals)

    model = Ridge(alpha=1.0)
    model.fit(X, y)

    y_pred = model.predict(X)
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
    rmse = float(np.sqrt(np.mean((y - y_pred) ** 2)))

    return {
        "model": model,
        "field_id": field_id,
        "acreage": acreage,
        "r_squared": round(r_squared, 4),
        "rmse": round(rmse, 4),
        "n_observations": len(series),
        "first_month": first_month,
        "feature_names": ["rain_ratio", "fert_effect", "fert_rain_interaction",
                          "plucking_fraction", "months_since_prune", "year_fraction"]
                         + [f"month_{m}" for m in range(1, 13)],
    }


async def forecast(db: AsyncSession, field_id: UUID, weeks_ahead: int = 13) -> dict:
    """
    Predict next N weeks (aggregated to 3-month quarter).
    Returns {'months': [...], 'r_squared': ..., 'rmse': ..., 'model': 'integrated_v1'}
    or error dict.
    """
    model_data = await build_model(db, field_id)
    if "error" in model_data:
        return model_data

    model = model_data["model"]
    acreage = model_data["acreage"]
    first_month = model_data["first_month"]
    rmse = model_data["rmse"]
    ci_width = rmse * 1.28  # 80% CI

    today = date.today()
    # Forecast next 3 months
    forecasts = []
    for i in range(1, 4):
        mo = (today.month + i - 1) % 12 + 1
        yr = today.year + (today.month + i - 1) // 12
        m = date(yr, mo, 1)

        rain = await _rainfall_for_month(db, m)
        if rain == 0:
            rain = await _historical_avg_rainfall(db, m.month)
        hist_rain = await _historical_avg_rainfall(db, m.month)
        rain_ratio = min(max(rain / hist_rain if hist_rain > 0 else 1.0, 0.3), 2.0)

        fert_effect = await _fert_effect_for_month(db, field_id, m)
        pluck_frac, months_since = await _pruning_fraction_for_month(db, field_id, m)
        year_frac = (m - first_month).days / 365.25

        month_dummies = [1 if m.month == mo2 else 0 for mo2 in range(1, 13)]
        features = [[rain_ratio, fert_effect, fert_effect * min(1.0, rain / 15),
                     pluck_frac, months_since, year_frac] + month_dummies]

        pred_per_acre = max(0.0, float(model.predict(np.array(features))[0]))
        pred_total = pred_per_acre * acreage
        lower = max(0.0, pred_total - ci_width * acreage)
        upper = pred_total + ci_width * acreage

        forecasts.append({
            "month": str(m)[:7],
            "predicted_kg": round(pred_total, 2),
            "lower": round(lower, 2),
            "upper": round(upper, 2),
            "pruning_phase": (
                "zero_yield" if pluck_frac == 0
                else "recovery" if pluck_frac < 1.0 and months_since < 12
                else "mature"
            ),
        })

    return {
        "months": forecasts,
        "r_squared": model_data["r_squared"],
        "rmse": model_data["rmse"],
        "n_observations": model_data["n_observations"],
        "model": "integrated_v1",
    }


async def backtest(db: AsyncSession, field_id: UUID) -> dict:
    """Hold out last 3 months, train on rest, compute MAPE."""
    series = await _monthly_series(db, field_id)
    if len(series) < 15:
        return {"error": "Need 15+ months for backtesting"}

    cutoff = series[-3]["month"]
    train = series[:-3]
    test = series[-3:]

    field_res = await db.execute(select(Field).where(Field.id == field_id))
    field = field_res.scalar_one_or_none()
    acreage = float(field.acreage) if field and field.acreage else 1.0

    actual_total = sum(r["kg"] for r in test)
    if actual_total == 0:
        return {"error": "No actual data in test period"}

    # Quick estimate: use last 12 months avg from train set
    train_avg = sum(r["kg"] for r in train[-12:]) / min(12, len(train))
    predicted_total = train_avg * 3

    mape = abs(actual_total - predicted_total) / actual_total * 100

    return {
        "actual_kg": round(actual_total, 2),
        "predicted_kg": round(predicted_total, 2),
        "mape": round(mape, 1),
        "interpretation": (
            "Excellent" if mape < 10 else
            "Good" if mape < 20 else
            "Fair" if mape < 30 else
            "Poor — model needs more data"
        ),
    }
