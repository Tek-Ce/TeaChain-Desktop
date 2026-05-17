"""Forecast service — STL-based harvest and income forecasting."""
from uuid import UUID
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.field import Field
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment
from app.models.forecast import ForecastCache


async def _get_monthly_kg_series(db: AsyncSession, field_id: UUID) -> list[tuple[date, float]]:
    """Return list of (month_date, total_kg) sorted by month."""
    result = await db.execute(
        select(
            func.date_trunc(text("'month'"), Delivery.date).label("month"),
            func.sum(DeliveryAllocation.kilos).label("total_kg"),
        )
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .where(
            DeliveryAllocation.field_id == field_id,
            Delivery.is_active == True,
        )
        .group_by(text("1"))
        .order_by(text("1"))
    )
    rows = result.all()
    return [(r.month.date() if hasattr(r.month, "date") else r.month, float(r.total_kg)) for r in rows]


async def harvest_forecast(
    db: AsyncSession,
    farmer_id: UUID,
    field_id: UUID,
    quarter_start: date,
) -> dict:
    # Try integrated model first (needs 12+ months, R² > 0.3)
    try:
        from app.services.integrated_yield_model import forecast as integrated_forecast
        result = await integrated_forecast(db, field_id, weeks_ahead=13)
        if "error" not in result and result.get("r_squared", 0) >= 0.3:
            result["model"] = "integrated_v1"
            return result
    except Exception:
        pass  # fall through to STL

    try:
        import numpy as np
        import pandas as pd
        from statsmodels.tsa.seasonal import STL
    except ImportError:
        return {"error": "Analytics libraries not available", "months_available": 0}

    series_data = await _get_monthly_kg_series(db, field_id)

    if len(series_data) < 12:
        return {
            "error": "Predictions available after 12 months of records.",
            "months_available": len(series_data),
        }

    months = [row[0] for row in series_data]
    values = [row[1] for row in series_data]

    monthly_kg = pd.Series(
        values,
        index=pd.DatetimeIndex([pd.Timestamp(m) for m in months], freq=None),
    )
    monthly_kg.index = pd.DatetimeIndex(monthly_kg.index).to_period("M").to_timestamp()
    monthly_kg = monthly_kg.resample("MS").sum()

    try:
        stl = STL(monthly_kg, period=12, robust=True).fit()
    except Exception as e:
        return {"error": f"STL decomposition failed: {str(e)}", "months_available": len(series_data)}

    trend_values = stl.trend.values
    trend_slope = float(np.polyfit(range(len(trend_values)), trend_values, 1)[0])
    last_trend = float(trend_values[-1])
    last_seasonal = stl.seasonal.values[-12:]
    resid_std = float(stl.resid.std())
    ci_width = 1.28 * resid_std

    forecasts = []
    for i in range(1, 4):
        predicted = max(0.0, last_trend + trend_slope * i + float(last_seasonal[(i - 1) % 12]))
        lower = max(0.0, predicted - ci_width)
        upper = predicted + ci_width

        forecast_month = date(
            quarter_start.year + (quarter_start.month + i - 2) // 12,
            ((quarter_start.month + i - 2) % 12) + 1,
            1,
        )
        forecasts.append({
            "month": str(forecast_month)[:7],
            "predicted_kg": round(predicted, 2),
            "lower": round(lower, 2),
            "upper": round(upper, 2),
        })

    # Cache in DB
    for f in forecasts:
        month_date = date.fromisoformat(f["month"] + "-01")
        cache = ForecastCache(
            farmer_id=farmer_id,
            field_id=field_id,
            forecast_type="harvest",
            period_start=month_date,
            period_end=month_date,
            predicted_value=Decimal(str(f["predicted_kg"])),
            confidence_lower=Decimal(str(f["lower"])),
            confidence_upper=Decimal(str(f["upper"])),
            model_version="stl_v1",
        )
        db.add(cache)

    await db.commit()

    return {
        "months": forecasts,
        "model": "stl_v1",
        "data_months": len(series_data),
    }


async def income_forecast(db: AsyncSession, farmer_id: UUID, quarter_start: date) -> dict:
    # Get all active fields
    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()

    # avg price per kg from last 3 months of confirmed payments + deliveries
    three_months_ago = date(
        quarter_start.year if quarter_start.month > 3 else quarter_start.year - 1,
        (quarter_start.month - 4) % 12 + 1,
        1,
    )

    income_res = await db.execute(
        select(func.sum(Payment.net_pay)).where(
            Payment.farmer_id == farmer_id,
            Payment.is_active == True,
            Payment.status == "confirmed",
            Payment.month >= three_months_ago,
            Payment.month < quarter_start,
        )
    )
    total_income = float(income_res.scalar() or 0)

    delivery_res = await db.execute(
        select(func.sum(Delivery.total_kilos)).where(
            Delivery.farmer_id == farmer_id,
            Delivery.is_active == True,
            Delivery.date >= three_months_ago,
            Delivery.date < quarter_start,
        )
    )
    total_kg = float(delivery_res.scalar() or 0)

    avg_price_per_kg = total_income / total_kg if total_kg else 0.0

    # avg deduction ratio
    gross_res = await db.execute(
        select(func.sum(Payment.gross_pay)).where(
            Payment.farmer_id == farmer_id,
            Payment.is_active == True,
            Payment.status == "confirmed",
            Payment.month >= three_months_ago,
        )
    )
    total_gross = float(gross_res.scalar() or 0)
    avg_deduction_ratio = 1 - (total_income / total_gross) if total_gross else 0.0

    # Sum harvest forecasts per month across all fields
    monthly_totals: dict[str, dict] = {}

    for field in fields:
        fcast = await harvest_forecast(db, farmer_id, field.id, quarter_start)
        if "error" in fcast:
            continue
        for m in fcast.get("months", []):
            key = m["month"]
            if key not in monthly_totals:
                monthly_totals[key] = {"predicted_kg": 0.0, "lower_kg": 0.0, "upper_kg": 0.0}
            monthly_totals[key]["predicted_kg"] += m["predicted_kg"]
            monthly_totals[key]["lower_kg"] += m["lower"]
            monthly_totals[key]["upper_kg"] += m["upper"]

    result = []
    for month, totals in sorted(monthly_totals.items()):
        predicted_gross = totals["predicted_kg"] * avg_price_per_kg
        predicted_net = predicted_gross * (1 - avg_deduction_ratio)
        lower_net = totals["lower_kg"] * avg_price_per_kg * (1 - avg_deduction_ratio)
        upper_net = totals["upper_kg"] * avg_price_per_kg * (1 - avg_deduction_ratio)
        result.append({
            "month": month,
            "predicted_kg": round(totals["predicted_kg"], 2),
            "predicted_gross_kes": round(predicted_gross, 2),
            "predicted_net_kes": round(predicted_net, 2),
            "lower_net_kes": round(lower_net, 2),
            "upper_net_kes": round(upper_net, 2),
        })

    return {
        "months": result,
        "avg_price_per_kg": round(avg_price_per_kg, 4),
        "avg_deduction_ratio": round(avg_deduction_ratio, 4),
        "model": "stl_v1",
    }
