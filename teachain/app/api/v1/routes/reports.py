"""Report routes — harvest summary, income/expense, activity impact, comprehensive."""
import csv
import io
from uuid import UUID
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, and_, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.services.report_service import (
    harvest_summary,
    income_expense_report,
    activity_impact_report,
    comprehensive_report,
)

router = APIRouter()


def _to_csv(data: dict | list, filename: str) -> StreamingResponse:
    """Convert dict or list of dicts to CSV streaming response."""
    output = io.StringIO()
    if isinstance(data, list) and data:
        writer = csv.DictWriter(output, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
    elif isinstance(data, dict):
        writer = csv.writer(output)
        for k, v in data.items():
            writer.writerow([k, v])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}.csv"},
    )


@router.get("/harvest-summary")
async def report_harvest_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    field_id: Optional[UUID] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    format: str = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await harvest_summary(db, farmer.id, start_date, end_date, field_id, factory_id)

    if format == "csv":
        # Flatten monthly series for CSV
        return _to_csv(data.get("monthly_series", []), "harvest_summary")

    return {"status": "success", "data": data, "message": "Harvest summary generated"}


@router.get("/income-expense")
async def report_income_expense(
    start_date: date = Query(...),
    end_date: date = Query(...),
    format: str = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await income_expense_report(db, farmer.id, start_date, end_date)

    if format == "csv":
        flat = {
            "gross_income": data["income"]["gross"],
            "net_income": data["income"]["net"],
            "deductions": data["income"]["deductions"],
            "wages": data["expenses"]["wages"],
            "pruning": data["expenses"]["pruning"],
            "input_costs": data["expenses"]["input_costs"],
            "other_expenses": data["expenses"]["other"],
            "total_expenses": data["expenses"]["total"],
            "net_position": data["net_position"],
        }
        return _to_csv(flat, "income_expense")

    return {"status": "success", "data": data, "message": "Income/expense report generated"}


@router.get("/activity-impact")
async def report_activity_impact(
    field_id: UUID = Query(...),
    type: str = Query(..., description="fertilizer or pruning"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await activity_impact_report(db, farmer.id, field_id, type)
    return {"status": "success", "data": data, "message": "Activity impact report generated"}


@router.get("/comprehensive")
async def report_comprehensive(
    start_date: date = Query(...),
    end_date: date = Query(...),
    format: str = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    data = await comprehensive_report(db, farmer.id, start_date, end_date)

    if format == "csv":
        # Export monthly series as CSV
        monthly = data.get("harvest_summary", {}).get("monthly_series", [])
        return _to_csv(monthly, "comprehensive_report")

    return {"status": "success", "data": data, "message": "Comprehensive report generated"}


@router.get("/statistics")
async def statistics_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    field_id: Optional[UUID] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Statistical analysis: trends, seasonality, YoY, correlation, factory/field share."""
    import numpy as np
    from scipy import stats

    from app.models.delivery import Delivery, DeliveryAllocation
    from app.models.payment import Payment
    from app.models.factory import Factory
    from app.models.field import Field

    # ── Monthly yield series ──────────────────────────────────────────────
    del_conds = [Delivery.farmer_id == farmer.id, Delivery.is_active == True,
                 Delivery.date >= start_date, Delivery.date <= end_date]
    if factory_id: del_conds.append(Delivery.factory_id == factory_id)

    if field_id:
        kg_q = (
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(DeliveryAllocation.kilos).label("kg"),
            )
            .join(DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id)
            .where(and_(*del_conds, DeliveryAllocation.field_id == field_id))
            .group_by(text("1")).order_by(text("1"))
        )
    else:
        kg_q = (
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(Delivery.total_kilos).label("kg"),
            ).where(and_(*del_conds)).group_by(text("1")).order_by(text("1"))
        )
    kg_rows = (await db.execute(kg_q)).all()
    monthly_yield = [{"month": str(r.m)[:7], "kilos": float(r.kg)} for r in kg_rows]

    # ── Monthly income series ─────────────────────────────────────────────
    inc_conds = [Payment.farmer_id == farmer.id, Payment.is_active == True,
                 Payment.status == "confirmed", Payment.month >= start_date, Payment.month <= end_date]
    if factory_id: inc_conds.append(Payment.factory_id == factory_id)

    inc_rows = (await db.execute(
        select(
            func.date_trunc(text("'month'"), Payment.month).label("m"),
            func.sum(Payment.net_pay).label("income"),
        ).where(and_(*inc_conds)).group_by(text("1")).order_by(text("1"))
    )).all()
    income_by_month = {str(r.m)[:7]: float(r.income) for r in inc_rows}

    # ── Year-over-year ────────────────────────────────────────────────────
    yoy_q = (
        select(
            func.extract("year", Delivery.date).label("yr"),
            func.sum(Delivery.total_kilos).label("kg"),
        ).where(and_(*del_conds)).group_by(text("1")).order_by(text("1"))
    )
    yoy_rows = (await db.execute(yoy_q)).all()
    yearly_totals = [{"year": int(r.yr), "kilos": float(r.kg)} for r in yoy_rows]

    # ── Seasonal averages (average KG by calendar month across all years) ─
    seas_q = (
        select(
            func.extract("month", Delivery.date).label("mon"),
            func.avg(Delivery.total_kilos).label("avg_kg"),
            func.sum(Delivery.total_kilos).label("total_kg"),
            func.count(Delivery.id).label("n"),
        ).where(and_(*del_conds)).group_by(text("1")).order_by(text("1"))
    )
    seas_rows = (await db.execute(seas_q)).all()
    MNAMES = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    seasonal_avg = [
        {"month_num": int(r.mon), "month_name": MNAMES[int(r.mon)-1],
         "avg_kilos": round(float(r.avg_kg), 2), "total_kilos": round(float(r.total_kg), 2),
         "delivery_count": int(r.n)}
        for r in seas_rows
    ]

    # ── Factory share ─────────────────────────────────────────────────────
    fac_q = (
        select(Factory.name, func.sum(Delivery.total_kilos).label("kg"))
        .join(Factory, Delivery.factory_id == Factory.id)
        .where(and_(*del_conds)).group_by(Factory.name).order_by(text("2 desc"))
    )
    fac_rows = (await db.execute(fac_q)).all()
    total_kg_all = sum(float(r.kg) for r in fac_rows) or 1
    factory_share = [
        {"factory": r.name, "kilos": round(float(r.kg), 2),
         "pct": round(float(r.kg) / total_kg_all * 100, 1)}
        for r in fac_rows
    ]

    # ── Field share ───────────────────────────────────────────────────────
    alloc_conds = [Delivery.farmer_id == farmer.id, Delivery.is_active == True,
                   Delivery.date >= start_date, Delivery.date <= end_date]
    if factory_id: alloc_conds.append(Delivery.factory_id == factory_id)
    fld_q = (
        select(Field.name, func.sum(DeliveryAllocation.kilos).label("kg"))
        .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
        .join(Field, DeliveryAllocation.field_id == Field.id)
        .where(and_(*alloc_conds))
        .group_by(Field.name).order_by(text("2 desc"))
    )
    fld_rows = (await db.execute(fld_q)).all()
    total_alloc = sum(float(r.kg) for r in fld_rows) or 1
    field_share = [
        {"field": r.name, "kilos": round(float(r.kg), 2),
         "pct": round(float(r.kg) / total_alloc * 100, 1)}
        for r in fld_rows
    ]

    # ── Trend + correlation ───────────────────────────────────────────────
    trend = None
    correlation = None
    if len(monthly_yield) >= 3:
        kg_vals = np.array([m["kilos"] for m in monthly_yield])
        x = np.arange(len(kg_vals), dtype=float)
        slope, intercept, r_val, p_val, _ = stats.linregress(x, kg_vals)
        trend = {
            "slope_kg_per_month": round(float(slope), 3),
            "r_squared": round(float(r_val ** 2), 4),
            "p_value": round(float(p_val), 4),
            "direction": "increasing" if slope > 0.1 else "decreasing" if slope < -0.1 else "stable",
            "significant": bool(p_val < 0.05),
        }

        # Correlation: monthly yield vs monthly income (matched months)
        common = sorted(set(m["month"] for m in monthly_yield) & set(income_by_month.keys()))
        if len(common) >= 3:
            y_kg  = np.array([next(m["kilos"] for m in monthly_yield if m["month"] == mo) for mo in common])
            y_inc = np.array([income_by_month[mo] for mo in common])
            r_yi, p_yi = stats.pearsonr(y_kg, y_inc)
            correlation = {
                "yield_vs_income": {
                    "r": round(float(r_yi), 4),
                    "p_value": round(float(p_yi), 4),
                    "significant": bool(p_yi < 0.05),
                    "strength": _corr_label(float(abs(r_yi))),
                },
            }

    return {
        "status": "success",
        "data": {
            "monthly_yield": monthly_yield,
            "income_by_month": [{"month": k, "income": v} for k, v in sorted(income_by_month.items())],
            "yearly_totals": yearly_totals,
            "seasonal_avg": seasonal_avg,
            "factory_share": factory_share,
            "field_share": field_share,
            "trend": trend,
            "correlation": correlation,
        },
        "message": "Statistics generated",
    }


def _corr_label(r: float) -> str:
    if r >= 0.7: return "strong"
    if r >= 0.4: return "moderate"
    if r >= 0.2: return "weak"
    return "negligible"


# ── Financial & Credit report routes ─────────────────────────────────────────

from app.services.financial_report_service import (
    income_statement, cash_flow_statement, field_performance,
    factory_comparison, efficiency_ratios, credit_summary, repayment_capacity,
)


@router.get("/income-statement")
async def report_income_statement(
    start_date: date = Query(...), end_date: date = Query(...),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await income_statement(db, farmer.id, start_date, end_date)
    return {"status": "success", "data": data, "message": "Income statement generated"}


@router.get("/cash-flow")
async def report_cash_flow(
    start_date: date = Query(...), end_date: date = Query(...),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await cash_flow_statement(db, farmer.id, start_date, end_date)
    return {"status": "success", "data": data, "message": "Cash flow statement generated"}


@router.get("/field-performance")
async def report_field_performance(
    start_date: date = Query(...), end_date: date = Query(...),
    field_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await field_performance(db, farmer.id, start_date, end_date, field_id)
    return {"status": "success", "data": data, "message": "Field performance report generated"}


@router.get("/factory-comparison")
async def report_factory_comparison(
    start_date: date = Query(...), end_date: date = Query(...),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await factory_comparison(db, farmer.id, start_date, end_date)
    return {"status": "success", "data": data, "message": "Factory comparison generated"}


@router.get("/efficiency-ratios")
async def report_efficiency_ratios(
    start_date: date = Query(...), end_date: date = Query(...),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await efficiency_ratios(db, farmer.id, start_date, end_date)
    return {"status": "success", "data": data, "message": "Efficiency ratios generated"}


@router.get("/credit-summary")
async def report_credit_summary(
    lookback_months: int = Query(12),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await credit_summary(db, farmer.id, lookback_months)
    return {"status": "success", "data": data, "message": "Credit summary generated"}


@router.get("/repayment-capacity")
async def report_repayment_capacity(
    lookback_months: int = Query(12),
    loan_tenure_months: int = Query(24),
    farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db),
):
    data = await repayment_capacity(db, farmer.id, lookback_months, loan_tenure_months)
    return {"status": "success", "data": data, "message": "Repayment capacity assessed"}


@router.get("/export-pdf")
async def export_pdf_report(
    start_date: date = Query(...),
    end_date: date = Query(...),
    field_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Generate and download a comprehensive farm business report as PDF."""
    from app.services.pdf_report_service import generate_farm_report

    pdf_bytes = await generate_farm_report(
        db=db,
        farmer_id=farmer.id,
        farmer_name=farmer.name,
        farmer_phone=str(farmer.phone),
        start_date=start_date,
        end_date=end_date,
        field_id=field_id,
    )
    filename = f"TeaChain_Report_{start_date}_{end_date}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ══════════════════════════════════════════════════════════════════════════════
# SCOPED AGGREGATOR REPORTS
# ══════════════════════════════════════════════════════════════════════════════

from datetime import datetime, timezone
from app.services.weather_service import get_correlation
from app.services.forecast_service import income_forecast
from app.services.excel_export_service import (
    build_production_xlsx, build_financial_xlsx, build_credit_xlsx,
)
from app.services.activity_analysis_service import (
    fertilizer_full_analysis,
    pruning_full_analysis,
    weather_production_overlay,
)


def _period_str(start_date, end_date):
    return f"{start_date.strftime('%b%Y')}-{end_date.strftime('%b%Y')}"


def _xlsx_response(data: bytes, filename: str) -> StreamingResponse:
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _pdf_response(data: bytes, filename: str) -> StreamingResponse:
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── 1. Production Report ──────────────────────────────────────────────────────

@router.get("/production-report")
async def production_report(
    start_date: date = Query(...),
    end_date:   date = Query(...),
    field_id:   Optional[UUID] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    format:     str  = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Harvest, field performance, activity impact, statistics, weather, forecast."""
    from app.services.pdf_report_service import generate_farm_report, _fetch_statistics

    # Gather all production-scoped data
    harvest   = await harvest_summary(db, farmer.id, start_date, end_date, field_id, factory_id)
    fld_perf  = await field_performance(db, farmer.id, start_date, end_date, field_id)
    stats     = await _fetch_statistics(db, farmer.id, start_date, end_date)
    weather   = await get_correlation(db, farmer.id, field_id)

    # Deep analytical activity data per field
    fld_rows = fld_perf.get("fields", [])
    activity_analysis_by_field = []
    for fld in fld_rows:
        fid = UUID(fld["field_id"])
        fert_analysis   = await fertilizer_full_analysis(db, farmer.id, fid, start_date, end_date)
        pruning_analysis = await pruning_full_analysis(db, farmer.id, fid)
        activity_analysis_by_field.append({
            "field_id":         fld["field_id"],
            "field_name":       fld["field_name"],
            "fertilizer_analysis": fert_analysis,
            "pruning_analysis":    pruning_analysis,
        })

    # Enhanced weather overlay
    weather_overlay = await weather_production_overlay(db, farmer.id, start_date, end_date)

    # Forecast (best-effort)
    from app.utils.date_utils import next_quarter_start
    try:
        forecast = await income_forecast(db, farmer.id, next_quarter_start())
    except Exception:
        forecast = None

    data = {
        "report_type":  "production",
        "period":       {"start": str(start_date), "end": str(end_date)},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sections": {
            "harvest_summary":      harvest,
            "field_performance":    fld_perf,
            "activity_impact":      {"fields": activity_analysis_by_field},
            "statistics":           {
                "monthly_yield":  stats["monthly_yield"],
                "yearly_totals":  stats["yearly"],
                "seasonal_avg":   stats["seasonal"],
                "trend":          stats.get("trend"),
                "correlation":    stats.get("correlation"),
                "bonuses":        stats.get("bonuses", []),
            },
            "weather_correlation":  weather_overlay,
            "forecast":             forecast,
        },
    }

    if format == "xlsx":
        xlsx = build_production_xlsx({
            **data["sections"],
            "period": data["period"],
        })
        return _xlsx_response(xlsx, f"TeaChain_Production_{_period_str(start_date, end_date)}.xlsx")

    if format == "pdf":
        pdf_bytes = await generate_farm_report(
            db=db, farmer_id=farmer.id,
            farmer_name=farmer.name, farmer_phone=str(farmer.phone),
            start_date=start_date, end_date=end_date,
            field_id=field_id, report_type="production",
        )
        return _pdf_response(pdf_bytes, f"TeaChain_Production_{_period_str(start_date, end_date)}.pdf")

    return {"status": "success", "data": data, "message": "Production report generated"}


# ── 2. Financial Report ───────────────────────────────────────────────────────

@router.get("/financial-report")
async def financial_report(
    start_date: date = Query(...),
    end_date:   date = Query(...),
    format:     str  = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Income statement, cash flow, efficiency ratios, factory comparison."""
    from app.services.pdf_report_service import generate_farm_report

    inc_stmt = await income_statement(db, farmer.id, start_date, end_date)
    cf       = await cash_flow_statement(db, farmer.id, start_date, end_date)
    eff      = await efficiency_ratios(db, farmer.id, start_date, end_date)
    fac_cmp  = await factory_comparison(db, farmer.id, start_date, end_date)

    data = {
        "report_type":  "financial",
        "period":       {"start": str(start_date), "end": str(end_date)},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sections": {
            "income_statement":   inc_stmt,
            "cash_flow":          cf,
            "efficiency_ratios":  eff,
            "factory_comparison": fac_cmp,
        },
    }

    if format == "xlsx":
        xlsx = build_financial_xlsx({
            **data["sections"],
            "period": data["period"],
        })
        return _xlsx_response(xlsx, f"TeaChain_Financial_{_period_str(start_date, end_date)}.xlsx")

    if format == "pdf":
        pdf_bytes = await generate_farm_report(
            db=db, farmer_id=farmer.id,
            farmer_name=farmer.name, farmer_phone=str(farmer.phone),
            start_date=start_date, end_date=end_date,
            report_type="financial",
        )
        return _pdf_response(pdf_bytes, f"TeaChain_Financial_{_period_str(start_date, end_date)}.pdf")

    return {"status": "success", "data": data, "message": "Financial report generated"}


# ── 3. Credit Report ──────────────────────────────────────────────────────────

@router.get("/credit-report")
async def credit_report(
    lookback_months:    int = Query(12),
    loan_tenure_months: int = Query(24),
    format: str = Query("json"),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Farm summary, repayment capacity, key ratios — lender-ready."""
    from app.services.pdf_report_service import generate_farm_report
    from app.utils.date_utils import next_quarter_start

    cs  = await credit_summary(db, farmer.id, lookback_months)
    rc  = await repayment_capacity(db, farmer.id, lookback_months, loan_tenure_months)

    # Key ratios subset from credit scorecard
    key_ratio_keys = [
        "net_profit_margin", "operating_expense_ratio",
        "income_stability_cv", "deduction_ratio", "income_trend",
    ]
    key_ratios = {k: cs["scorecard"][k] for k in key_ratio_keys if k in cs.get("scorecard", {})}

    try:
        forecast = await income_forecast(db, farmer.id, next_quarter_start())
    except Exception:
        forecast = None

    # Use period from credit summary
    period = cs.get("period", {})
    start_date = date.fromisoformat(period.get("start", str(date.today())))
    end_date   = date.fromisoformat(period.get("end",   str(date.today())))

    data = {
        "report_type":  "credit",
        "period":       period,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sections": {
            "farm_summary":       cs,
            "repayment_capacity": rc,
            "key_ratios":         key_ratios,
            "income_forecast":    forecast,
        },
    }

    if format == "xlsx":
        xlsx = build_credit_xlsx({
            "farm_summary":       cs,
            "repayment_capacity": rc,
            "period":             period,
        })
        return _xlsx_response(xlsx, f"TeaChain_Credit_Report.xlsx")

    if format == "pdf":
        pdf_bytes = await generate_farm_report(
            db=db, farmer_id=farmer.id,
            farmer_name=farmer.name, farmer_phone=str(farmer.phone),
            start_date=start_date, end_date=end_date,
            report_type="credit",
        )
        return _pdf_response(pdf_bytes, "TeaChain_Credit_Report.pdf")

    return {"status": "success", "data": data, "message": "Credit report generated"}


# ── Standalone deep analysis endpoints (used by ActivityPanel) ────────────────

@router.get("/fertilizer-analysis")
async def report_fertilizer_analysis(
    field_id:   UUID  = Query(...),
    start_date: date  = Query(...),
    end_date:   date  = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Application-to-application yield curves + type comparison + weather interaction for one field."""
    data = await fertilizer_full_analysis(db, farmer.id, field_id, start_date, end_date)
    return {"status": "success", "data": data}


@router.get("/pruning-analysis")
async def report_pruning_analysis(
    field_id: UUID = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Pruning cycle analysis with recovery curves, rainfall context, and cycle comparison."""
    data = await pruning_full_analysis(db, farmer.id, field_id)
    return {"status": "success", "data": data}


@router.get("/weather-overlay")
async def report_weather_overlay(
    start_date: date = Query(...),
    end_date:   date = Query(...),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Month-by-month rainfall vs production deviation overlay with dry-spell analysis."""
    data = await weather_production_overlay(db, farmer.id, start_date, end_date)
    return {"status": "success", "data": data}
