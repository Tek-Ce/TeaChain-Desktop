"""
Financial report service — FFSC-aligned reports for agricultural lending.
Covers: Income Statement, Cash Flow, Field Performance, Factory Comparison,
Efficiency Ratios, Credit Summary, Repayment Capacity.
"""
from uuid import UUID
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

import numpy as np
from scipy import stats
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.models.field import Field
from app.models.factory import Factory
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment, PaymentDeduction
from app.models.expense import Expense
from app.models.inventory import Inventory, InputAllocation
from app.models.bonus import BonusPayment

MONTH_NAMES = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]


# ── helpers ──────────────────────────────────────────────────────────────────

def _cv(values: list[float]) -> float:
    """Coefficient of variation as a percentage. Returns 0 if mean is zero."""
    if not values or len(values) < 2:
        return 0.0
    arr = np.array(values, dtype=float)
    return round(float(np.std(arr) / np.mean(arr) * 100) if np.mean(arr) else 0.0, 2)

def _trend_slope(values: list[float]) -> float:
    """Linear regression slope over index positions."""
    if len(values) < 3:
        return 0.0
    x = np.arange(len(values), dtype=float)
    slope, *_ = stats.linregress(x, np.array(values, dtype=float))
    return round(float(slope), 3)

def _ratio(num: float, den: float, pct: bool = True) -> float:
    if not den:
        return 0.0
    r = num / den
    return round(r * 100, 2) if pct else round(r, 4)

def _signal(value: float, green_thresh: float, red_thresh: float,
            higher_is_better: bool = True) -> str:
    if higher_is_better:
        return "green" if value >= green_thresh else "red" if value <= red_thresh else "amber"
    return "green" if value <= green_thresh else "red" if value >= red_thresh else "amber"


# ── 1. Income Statement (Farm P&L) ───────────────────────────────────────────

async def income_statement(
    db: AsyncSession, farmer_id: UUID,
    start_date: date, end_date: date,
) -> dict:
    """Detailed P&L with factory deduction breakdown and FFSC ratios."""
    # Payments + deductions per factory
    fac_res = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer_id, Factory.is_active == True)
    )
    factories = fac_res.scalars().all()

    pay_conds = [Payment.farmer_id == farmer_id, Payment.is_active == True,
                 Payment.status == "confirmed",
                 Payment.month >= start_date, Payment.month <= end_date]

    factories_income = []
    total_gross = total_deductions_sum = total_net = 0.0

    for fac in factories:
        rows = (await db.execute(
            select(Payment).where(*pay_conds, Payment.factory_id == fac.id)
        )).scalars().all()
        if not rows:
            continue
        gross = sum(float(p.gross_pay) for p in rows)
        net   = sum(float(p.net_pay)   for p in rows)
        ded   = gross - net
        payment_ids = [p.id for p in rows]

        # Deduction breakdown
        ded_rows = (await db.execute(
            select(PaymentDeduction.name, func.sum(PaymentDeduction.amount).label("amt"))
            .where(PaymentDeduction.payment_id.in_(payment_ids))
            .group_by(PaymentDeduction.name)
        )).all()
        deductions = {r.name: round(float(r.amt), 2) for r in ded_rows}

        # Kilos for this factory (to compute price/kg)
        kg_res = (await db.execute(
            select(func.sum(Delivery.total_kilos))
            .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
                   Delivery.factory_id == fac.id,
                   Delivery.date >= start_date, Delivery.date <= end_date)
        )).scalar() or 0
        kilos = float(kg_res)

        factories_income.append({
            "factory_id": str(fac.id), "factory": fac.name,
            "gross_pay": round(gross, 2), "net_pay": round(net, 2),
            "total_deductions": round(ded, 2), "deductions": deductions,
            "kilos": round(kilos, 2),
            "deduction_ratio": _ratio(ded, gross),
            "net_price_per_kg": round(net / kilos, 2) if kilos else 0.0,
        })
        total_gross += gross
        total_net   += net
        total_deductions_sum += ded

    # Expenses by category
    exp_conds = [Expense.farmer_id == farmer_id, Expense.is_active == True,
                 Expense.date >= start_date, Expense.date <= end_date]
    exp_rows = (await db.execute(
        select(Expense.category, func.sum(Expense.amount).label("amt"))
        .where(and_(*exp_conds)).group_by(Expense.category)
    )).all()
    expense_by_category = {r.category: round(float(r.amt), 2) for r in exp_rows}
    total_expenses = sum(expense_by_category.values())

    # Input allocation costs
    inp_res = (await db.execute(
        select(func.sum(InputAllocation.cost_attributed))
        .join(Field, InputAllocation.field_id == Field.id)
        .where(Field.farmer_id == farmer_id,
               InputAllocation.date >= start_date, InputAllocation.date <= end_date)
    )).scalar() or 0
    input_costs = round(float(inp_res), 2)
    expense_by_category["inputs"] = input_costs
    total_expenses += input_costs

    # Total kilos (all factories)
    total_kg_res = (await db.execute(
        select(func.sum(Delivery.total_kilos))
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
               Delivery.date >= start_date, Delivery.date <= end_date)
    )).scalar() or 0
    total_kilos = float(total_kg_res)

    # Confirmed auction bonuses in the period
    bonus_res = (await db.execute(
        select(func.sum(BonusPayment.total_bonus))
        .where(BonusPayment.farmer_id == farmer_id,
               BonusPayment.is_active == True,
               BonusPayment.status == "confirmed",
               BonusPayment.period_start >= start_date,
               BonusPayment.period_end <= end_date)
    )).scalar() or 0
    total_bonus = round(float(bonus_res), 2)

    # Per-factory bonus breakdown
    fac_bonus_res = (await db.execute(
        select(Factory.name, func.sum(BonusPayment.total_bonus).label("b"),
               func.sum(BonusPayment.total_kilos).label("k"))
        .join(BonusPayment, BonusPayment.factory_id == Factory.id)
        .where(BonusPayment.farmer_id == farmer_id,
               BonusPayment.is_active == True,
               BonusPayment.status == "confirmed",
               BonusPayment.period_start >= start_date,
               BonusPayment.period_end <= end_date)
        .group_by(Factory.name)
    )).all()
    bonus_by_factory = {r.name: round(float(r.b), 2) for r in fac_bonus_res}

    # Add bonus to each factory's income dict
    for fi in factories_income:
        fi["bonus"] = round(bonus_by_factory.get(fi["factory"], 0.0), 2)
        fi["total_income_incl_bonus"] = round(fi["net_pay"] + fi["bonus"], 2)

    total_net_incl_bonus = total_net + total_bonus
    net_farm_income = total_net_incl_bonus - total_expenses
    gross_profit_margin = _ratio(total_net_incl_bonus, total_gross + total_bonus)
    net_profit_margin   = _ratio(net_farm_income, total_net_incl_bonus)
    cost_per_kg         = round(total_expenses / total_kilos, 2) if total_kilos else 0.0
    net_price_per_kg    = round(total_net_incl_bonus / total_kilos, 2) if total_kilos else 0.0

    return {
        "period": {"start": str(start_date), "end": str(end_date)},
        "revenue": {
            "factories": factories_income,
            "total_gross": round(total_gross, 2),
            "total_deductions": round(total_deductions_sum, 2),
            "total_net": round(total_net, 2),
            "total_bonus": total_bonus,
            "total_net_incl_bonus": round(total_net_incl_bonus, 2),
            "deduction_ratio": _ratio(total_deductions_sum, total_gross),
        },
        "expenses": {
            "by_category": expense_by_category,
            "total": round(total_expenses, 2),
        },
        "bottom_line": {
            "net_farm_income": round(net_farm_income, 2),
            "total_kilos": round(total_kilos, 2),
            "cost_per_kg": cost_per_kg,
            "net_price_per_kg": net_price_per_kg,
            "bonus_per_kg": round(total_bonus / total_kilos, 4) if total_kilos else 0.0,
        },
        "ratios": {
            "gross_profit_margin":   {"value": gross_profit_margin, "unit": "%",
                                      "signal": _signal(gross_profit_margin, 75, 60)},
            "net_profit_margin":     {"value": net_profit_margin,   "unit": "%",
                                      "signal": _signal(net_profit_margin,   25, 10)},
            "deduction_ratio":       {"value": _ratio(total_deductions_sum, total_gross), "unit": "%",
                                      "signal": _signal(_ratio(total_deductions_sum, total_gross), 20, 30, False)},
            "operating_expense_ratio":{"value": _ratio(total_expenses, total_gross), "unit": "%",
                                      "signal": _signal(_ratio(total_expenses, total_gross), 60, 80, False)},
        },
    }


# ── 2. Cash Flow Statement ───────────────────────────────────────────────────

async def cash_flow_statement(
    db: AsyncSession, farmer_id: UUID,
    start_date: date, end_date: date,
) -> dict:
    """Monthly cash inflows (confirmed payments) vs outflows (expenses + input purchases)."""
    # Monthly income
    inc_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Payment.month).label("m"),
               func.sum(Payment.net_pay).label("income"))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_date, Payment.month <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    income_by_month = {str(r.m)[:7]: float(r.income) for r in inc_rows}

    # Monthly expenses (operational)
    exp_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Expense.date).label("m"),
               func.sum(Expense.amount).label("exp"))
        .where(Expense.farmer_id == farmer_id, Expense.is_active == True,
               Expense.date >= start_date, Expense.date <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    exp_by_month = {str(r.m)[:7]: float(r.exp) for r in exp_rows}

    # Monthly input purchases (actual cash outflow date)
    inv_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Inventory.purchase_date).label("m"),
               func.sum(Inventory.cost).label("cost"))
        .where(Inventory.farmer_id == farmer_id,
               Inventory.purchase_date >= start_date,
               Inventory.purchase_date <= end_date)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    inv_by_month = {str(r.m)[:7]: float(r.cost) for r in inv_rows}

    all_months = sorted(
        set(list(income_by_month) + list(exp_by_month) + list(inv_by_month))
    )
    monthly = []
    running = 0.0
    for m in all_months:
        inc  = income_by_month.get(m, 0.0)
        exp  = exp_by_month.get(m, 0.0)
        inv  = inv_by_month.get(m, 0.0)
        out  = exp + inv
        net  = inc - out
        running += net
        monthly.append({
            "month": m, "inflows": round(inc, 2),
            "operational_expenses": round(exp, 2),
            "input_purchases": round(inv, 2),
            "total_outflows": round(out, 2),
            "net_cash_flow": round(net, 2),
            "running_balance": round(running, 2),
            "surplus": net >= 0,
        })

    net_flows = [m["net_cash_flow"] for m in monthly]
    avg_monthly = round(float(np.mean(net_flows)), 2) if net_flows else 0.0
    tight_months = [m["month"] for m in monthly if not m["surplus"]]

    # Seasonal pattern: average by calendar month
    seasonal: dict[int, list] = {}
    for m in monthly:
        mon_num = int(m["month"].split("-")[1])
        seasonal.setdefault(mon_num, []).append(m["net_cash_flow"])
    seasonal_avg = [
        {"month_num": k, "month_name": MONTH_NAMES[k-1],
         "avg_net_cash_flow": round(float(np.mean(v)), 2)}
        for k, v in sorted(seasonal.items())
    ]

    return {
        "monthly": monthly,
        "summary": {
            "avg_monthly_net": avg_monthly,
            "tight_months": tight_months,
            "total_inflows": round(sum(m["inflows"] for m in monthly), 2),
            "total_outflows": round(sum(m["total_outflows"] for m in monthly), 2),
            "net_position": round(sum(net_flows), 2),
        },
        "seasonal_pattern": seasonal_avg,
    }


# ── 3. Field Performance ─────────────────────────────────────────────────────

async def field_performance(
    db: AsyncSession, farmer_id: UUID,
    start_date: date, end_date: date,
    field_id: Optional[UUID] = None,
) -> dict:
    """Per-field yield ranking, trend, input intensity, activity gap."""
    fld_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )
    fields = fld_res.scalars().all()
    if field_id:
        fields = [f for f in fields if f.id == field_id]

    results = []
    for fld in fields:
        alloc_conds = [
            DeliveryAllocation.field_id == fld.id,
            Delivery.is_active == True,
            Delivery.date >= start_date, Delivery.date <= end_date,
        ]
        kg_res = (await db.execute(
            select(func.sum(DeliveryAllocation.kilos))
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(and_(*alloc_conds))
        )).scalar() or 0
        total_kg = float(kg_res)
        acreage  = float(fld.acreage) if fld.acreage else 1.0
        yield_per_acre = round(total_kg / acreage, 2) if acreage else 0.0

        # Monthly yield series (for trend)
        monthly_rows = (await db.execute(
            select(func.date_trunc(text("'month'"), Delivery.date).label("m"),
                   func.sum(DeliveryAllocation.kilos).label("kg"))
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(and_(*alloc_conds))
            .group_by(text("1")).order_by(text("1"))
        )).all()
        monthly_series = [{"month": str(r.m)[:7], "kilos": float(r.kg)} for r in monthly_rows]
        slope = _trend_slope([m["kilos"] for m in monthly_series])

        # Input intensity (kg of input per acre)
        inp_res = (await db.execute(
            select(func.sum(InputAllocation.quantity))
            .where(InputAllocation.field_id == fld.id,
                   InputAllocation.date >= start_date,
                   InputAllocation.date <= end_date)
        )).scalar() or 0
        input_intensity = round(float(inp_res) / acreage, 2) if acreage else 0.0

        inp_cost_res = (await db.execute(
            select(func.sum(InputAllocation.cost_attributed))
            .where(InputAllocation.field_id == fld.id,
                   InputAllocation.date >= start_date,
                   InputAllocation.date <= end_date)
        )).scalar() or 0

        # Activity gap — days since last fertilizer or expense
        last_inp = (await db.execute(
            select(func.max(InputAllocation.date))
            .where(InputAllocation.field_id == fld.id)
        )).scalar()
        activity_gap = (date.today() - last_inp).days if last_inp else None

        results.append({
            "field_id": str(fld.id), "field_name": fld.name,
            "acreage": acreage, "total_kilos": round(total_kg, 2),
            "yield_per_acre": yield_per_acre,
            "monthly_series": monthly_series,
            "trend_slope": slope,
            "trend_direction": "improving" if slope > 0.5 else "declining" if slope < -0.5 else "stable",
            "input_intensity_kg_per_acre": input_intensity,
            "input_cost": round(float(inp_cost_res), 2),
            "activity_gap_days": activity_gap,
            "is_rented": fld.is_rented or False,
        })

    # Rank by yield per acre
    results.sort(key=lambda r: r["yield_per_acre"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    return {"fields": results, "period": {"start": str(start_date), "end": str(end_date)}}


# ── 4. Factory Comparison ────────────────────────────────────────────────────

async def factory_comparison(
    db: AsyncSession, farmer_id: UUID,
    start_date: date, end_date: date,
) -> dict:
    """Side-by-side factory comparison — deduction ratios, net price/kg, trends."""
    fac_res = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer_id, Factory.is_active == True)
    )
    factories = fac_res.scalars().all()

    results = []
    total_kg_all = 0.0

    for fac in factories:
        pay_rows = (await db.execute(
            select(Payment)
            .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
                   Payment.status == "confirmed",
                   Payment.factory_id == fac.id,
                   Payment.month >= start_date, Payment.month <= end_date)
            .order_by(Payment.month)
        )).scalars().all()

        if not pay_rows:
            continue

        gross = sum(float(p.gross_pay) for p in pay_rows)
        net   = sum(float(p.net_pay)   for p in pay_rows)
        ded   = gross - net

        # Kilos
        kg_res = (await db.execute(
            select(func.sum(Delivery.total_kilos))
            .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
                   Delivery.factory_id == fac.id,
                   Delivery.date >= start_date, Delivery.date <= end_date)
        )).scalar() or 0
        kilos = float(kg_res)
        total_kg_all += kilos

        # Monthly deduction ratio trend
        monthly_ded_ratios = []
        for p in pay_rows:
            gr = float(p.gross_pay)
            dt = float(p.gross_pay) - float(p.net_pay)
            monthly_ded_ratios.append({"month": str(p.month)[:7],
                                       "deduction_ratio": _ratio(dt, gr)})

        ded_trend = _trend_slope([m["deduction_ratio"] for m in monthly_ded_ratios])

        # Monthly net price/kg
        del_month_rows = (await db.execute(
            select(func.date_trunc(text("'month'"), Delivery.date).label("m"),
                   func.sum(Delivery.total_kilos).label("kg"))
            .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
                   Delivery.factory_id == fac.id,
                   Delivery.date >= start_date, Delivery.date <= end_date)
            .group_by(text("1")).order_by(text("1"))
        )).all()
        monthly_kg = {str(r.m)[:7]: float(r.kg) for r in del_month_rows}

        pay_month = {str(p.month)[:7]: (float(p.gross_pay), float(p.net_pay)) for p in pay_rows}
        price_series = []
        for m in sorted(set(list(monthly_kg) + list(pay_month))):
            kg_m  = monthly_kg.get(m, 0)
            net_m = pay_month.get(m, (0, 0))[1]
            price_series.append({"month": m, "net_price_per_kg": round(net_m / kg_m, 2) if kg_m else 0.0})

        # Deduction breakdown
        pay_ids = [p.id for p in pay_rows]
        ded_rows = (await db.execute(
            select(PaymentDeduction.name, func.sum(PaymentDeduction.amount).label("amt"))
            .where(PaymentDeduction.payment_id.in_(pay_ids))
            .group_by(PaymentDeduction.name)
        )).all()
        deduction_breakdown = {r.name: round(float(r.amt), 2) for r in ded_rows}

        results.append({
            "factory_id": str(fac.id), "factory": fac.name,
            "total_gross": round(gross, 2), "total_net": round(net, 2),
            "total_deductions": round(ded, 2),
            "deduction_ratio": _ratio(ded, gross),
            "deduction_breakdown": deduction_breakdown,
            "kilos": round(kilos, 2),
            "net_price_per_kg": round(net / kilos, 2) if kilos else 0.0,
            "deduction_trend": ded_trend,
            "deduction_trend_label": "improving" if ded_trend < -0.1 else "worsening" if ded_trend > 0.1 else "stable",
            "monthly_deduction_ratios": monthly_ded_ratios,
            "monthly_price_series": price_series,
        })

    # Add volume share
    for r in results:
        r["volume_share"] = _ratio(r["kilos"], total_kg_all) if total_kg_all else 0.0

    results.sort(key=lambda r: r["net_price_per_kg"], reverse=True)

    return {"factories": results, "total_kilos": round(total_kg_all, 2),
            "period": {"start": str(start_date), "end": str(end_date)}}


# ── 5. Efficiency Ratios ─────────────────────────────────────────────────────

async def efficiency_ratios(
    db: AsyncSession, farmer_id: UUID,
    start_date: date, end_date: date,
) -> dict:
    """FFSC-aligned financial efficiency ratios."""
    # Gross income
    gross_res = (await db.execute(
        select(func.sum(Payment.gross_pay))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_date, Payment.month <= end_date)
    )).scalar() or 0
    gross_income = float(gross_res)

    net_res = (await db.execute(
        select(func.sum(Payment.net_pay))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_date, Payment.month <= end_date)
    )).scalar() or 0
    net_income = float(net_res)
    total_deductions = gross_income - net_income

    # Expenses by category
    exp_rows = (await db.execute(
        select(Expense.category, func.sum(Expense.amount).label("amt"))
        .where(Expense.farmer_id == farmer_id, Expense.is_active == True,
               Expense.date >= start_date, Expense.date <= end_date)
        .group_by(Expense.category)
    )).all()
    exp_map = {r.category: float(r.amt) for r in exp_rows}
    wage_costs    = exp_map.get("wages", 0.0)
    pruning_costs = exp_map.get("pruning", 0.0)
    other_costs   = sum(v for k, v in exp_map.items() if k not in ("wages", "pruning"))

    inp_res = (await db.execute(
        select(func.sum(InputAllocation.cost_attributed))
        .join(Field, InputAllocation.field_id == Field.id)
        .where(Field.farmer_id == farmer_id,
               InputAllocation.date >= start_date, InputAllocation.date <= end_date)
    )).scalar() or 0
    input_costs = float(inp_res)

    total_operating = wage_costs + input_costs + pruning_costs + other_costs
    net_farm_income = net_income - total_operating

    # Inventory value (current asset estimate)
    inv_rows = (await db.execute(
        select(Inventory.cost, Inventory.quantity,
               func.coalesce(func.sum(InputAllocation.quantity), 0).label("used"))
        .outerjoin(InputAllocation, InputAllocation.inventory_id == Inventory.id)
        .where(Inventory.farmer_id == farmer_id, Inventory.is_active == True)
        .group_by(Inventory.id, Inventory.cost, Inventory.quantity)
    )).all()
    inv_value = sum(
        (float(r.quantity) - float(r.used)) / float(r.quantity) * float(r.cost)
        if float(r.quantity) else 0.0
        for r in inv_rows
    )

    ratios = {
        "operating_expense_ratio": {
            "value": _ratio(total_operating, gross_income), "unit": "%",
            "benchmark": "< 60% strong, > 80% weak",
            "signal": _signal(_ratio(total_operating, gross_income), 60, 80, False),
        },
        "labour_expense_ratio": {
            "value": _ratio(wage_costs, gross_income), "unit": "%",
            "benchmark": "< 30% strong, > 45% weak",
            "signal": _signal(_ratio(wage_costs, gross_income), 30, 45, False),
        },
        "input_expense_ratio": {
            "value": _ratio(input_costs, gross_income), "unit": "%",
            "benchmark": "< 15% strong, > 25% investigate",
            "signal": _signal(_ratio(input_costs, gross_income), 15, 25, False),
        },
        "deduction_expense_ratio": {
            "value": _ratio(total_deductions, gross_income), "unit": "%",
            "benchmark": "< 20% normal",
            "signal": _signal(_ratio(total_deductions, gross_income), 20, 30, False),
        },
        "net_income_ratio": {
            "value": _ratio(net_farm_income, gross_income), "unit": "%",
            "benchmark": "> 20% strong, < 5% weak",
            "signal": _signal(_ratio(net_farm_income, gross_income), 20, 5),
        },
        "asset_turnover_ratio": {
            "value": _ratio(gross_income, inv_value) if inv_value else None, "unit": "%",
            "benchmark": "Higher = more efficient",
            "signal": "green" if inv_value and gross_income / inv_value > 1 else "amber",
        },
    }

    return {
        "period": {"start": str(start_date), "end": str(end_date)},
        "inputs": {
            "gross_income": round(gross_income, 2), "net_income": round(net_income, 2),
            "total_deductions": round(total_deductions, 2),
            "wage_costs": round(wage_costs, 2), "input_costs": round(input_costs, 2),
            "pruning_costs": round(pruning_costs, 2), "other_costs": round(other_costs, 2),
            "total_operating": round(total_operating, 2),
            "net_farm_income": round(net_farm_income, 2), "inventory_value": round(inv_value, 2),
        },
        "ratios": ratios,
    }


# ── 6. Credit Summary (Lender-Ready) ────────────────────────────────────────

async def credit_summary(
    db: AsyncSession, farmer_id: UUID,
    lookback_months: int = 12,
) -> dict:
    """One-page farm financial summary for SACCO/MFI/bank evaluation."""
    end_d   = date.today()
    start_d = date(end_d.year - (lookback_months // 12), end_d.month, 1) \
              if lookback_months >= 12 \
              else date(end_d.year, max(1, end_d.month - lookback_months), 1)

    # Monthly income series
    inc_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Payment.month).label("m"),
               func.sum(Payment.net_pay).label("income"),
               func.sum(Payment.gross_pay).label("gross"))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_d, Payment.month <= end_d)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    monthly_income = [float(r.income) for r in inc_rows]
    monthly_gross  = [float(r.gross)  for r in inc_rows]
    monthly_income_series = [{"month": str(r.m)[:7], "income": float(r.income)} for r in inc_rows]

    # Monthly kg series
    kg_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Delivery.date).label("m"),
               func.sum(Delivery.total_kilos).label("kg"))
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
               Delivery.date >= start_d, Delivery.date <= end_d)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    monthly_kg = [float(r.kg) for r in kg_rows]

    # Monthly expenses
    exp_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Expense.date).label("m"),
               func.sum(Expense.amount).label("exp"))
        .where(Expense.farmer_id == farmer_id, Expense.is_active == True,
               Expense.date >= start_d, Expense.date <= end_d)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    monthly_exp = [float(r.exp) for r in exp_rows]

    avg_income  = round(float(np.mean(monthly_income)), 2) if monthly_income else 0.0
    avg_expense = round(float(np.mean(monthly_exp)),    2) if monthly_exp    else 0.0
    avg_surplus = round(avg_income - avg_expense,       2)

    total_gross  = sum(monthly_gross)
    total_net    = sum(monthly_income)
    total_exp    = sum(monthly_exp)
    total_ded    = total_gross - total_net
    total_profit = total_net - total_exp

    inc_cv = _cv(monthly_income)
    kg_cv  = _cv(monthly_kg)
    inc_trend = _trend_slope(monthly_income)

    # Farm info
    fld_res = (await db.execute(
        select(Field).where(Field.farmer_id == farmer_id, Field.is_active == True)
    )).scalars().all()
    fac_res = (await db.execute(
        select(Factory).where(Factory.farmer_id == farmer_id, Factory.is_active == True)
    )).scalars().all()
    total_acreage = sum(float(f.acreage or 0) for f in fld_res)

    # Inventory value
    inv_rows = (await db.execute(
        select(Inventory.cost, Inventory.quantity,
               func.coalesce(func.sum(InputAllocation.quantity), 0).label("used"))
        .outerjoin(InputAllocation, InputAllocation.inventory_id == Inventory.id)
        .where(Inventory.farmer_id == farmer_id, Inventory.is_active == True)
        .group_by(Inventory.id, Inventory.cost, Inventory.quantity)
    )).all()
    inv_value = round(sum(
        (float(r.quantity) - float(r.used)) / float(r.quantity) * float(r.cost)
        if float(r.quantity) else 0.0
        for r in inv_rows
    ), 2)

    # Factory diversification
    fac_kg_rows = (await db.execute(
        select(Factory.name, func.sum(Delivery.total_kilos).label("kg"))
        .join(Factory, Delivery.factory_id == Factory.id)
        .where(Delivery.farmer_id == farmer_id, Delivery.is_active == True,
               Delivery.date >= start_d, Delivery.date <= end_d)
        .group_by(Factory.name)
    )).all()
    total_fac_kg = sum(float(r.kg) for r in fac_kg_rows) or 1
    max_fac_share = max((_ratio(float(r.kg), total_fac_kg) for r in fac_kg_rows), default=0.0)

    def _sig(v, g, r, hib=True):
        return {"value": v, "signal": _signal(v, g, r, hib)}

    scorecard = {
        "net_profit_margin":        _sig(_ratio(total_profit, total_net),    25,  10),
        "operating_expense_ratio":  _sig(_ratio(total_exp, total_gross),     60,  80, False),
        "income_stability_cv":      _sig(inc_cv,  30,  50, False),
        "production_stability_cv":  _sig(kg_cv,   25,  40, False),
        "deduction_ratio":          _sig(_ratio(total_ded, total_gross),     20,  30, False),
        "factory_diversification":  {"value": len(fac_kg_rows), "signal": "green" if len(fac_kg_rows) > 1 else "amber"},
        "data_coverage_months":     {"value": len(monthly_income), "signal": "green" if len(monthly_income) >= 12 else "amber"},
        "income_trend":             {"value": round(inc_trend, 2), "signal": "green" if inc_trend > 0 else "red"},
    }

    return {
        "period_months": lookback_months,
        "period": {"start": str(start_d), "end": str(end_d)},
        "farm": {
            "num_fields": len(fld_res), "total_acreage": round(total_acreage, 2),
            "num_factories": len(fac_res), "largest_factory_share": max_fac_share,
        },
        "income_summary": {
            "total_gross": round(total_gross, 2), "total_net": round(total_net, 2),
            "total_deductions": round(total_ded, 2),
            "avg_monthly_income": avg_income,
        },
        "expense_summary": {
            "total_expenses": round(total_exp, 2), "avg_monthly_expenses": avg_expense,
        },
        "profitability": {
            "total_net_farm_income": round(total_profit, 2),
            "avg_monthly_surplus": avg_surplus,
            "net_profit_margin": _ratio(total_profit, total_net),
        },
        "stability": {
            "income_cv": inc_cv, "production_cv": kg_cv,
            "income_trend_per_month": round(inc_trend, 2),
        },
        "assets": {"inventory_value": inv_value},
        "scorecard": scorecard,
        "monthly_income_series": monthly_income_series,
    }


# ── 7. Repayment Capacity ────────────────────────────────────────────────────

async def repayment_capacity(
    db: AsyncSession, farmer_id: UUID,
    lookback_months: int = 12,
    loan_tenure_months: int = 24,
) -> dict:
    """Loan repayment capacity assessment."""
    end_d   = date.today()
    start_d = date(end_d.year - 1, end_d.month, 1) if lookback_months >= 12 \
              else date(end_d.year, max(1, end_d.month - lookback_months), 1)

    # Monthly income
    inc_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Payment.month).label("m"),
               func.sum(Payment.net_pay).label("income"))
        .where(Payment.farmer_id == farmer_id, Payment.is_active == True,
               Payment.status == "confirmed",
               Payment.month >= start_d, Payment.month <= end_d)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    monthly_income = [(str(r.m)[:7], float(r.income)) for r in inc_rows]

    # Monthly expenses
    exp_rows = (await db.execute(
        select(func.date_trunc(text("'month'"), Expense.date).label("m"),
               func.sum(Expense.amount).label("exp"))
        .where(Expense.farmer_id == farmer_id, Expense.is_active == True,
               Expense.date >= start_d, Expense.date <= end_d)
        .group_by(text("1")).order_by(text("1"))
    )).all()
    exp_map = {str(r.m)[:7]: float(r.exp) for r in exp_rows}

    monthly_surplus = []
    monthly_detail  = []
    for m, inc in monthly_income:
        exp = exp_map.get(m, 0.0)
        sur = inc - exp
        monthly_surplus.append(sur)
        monthly_detail.append({"month": m, "income": round(inc, 2),
                                "expenses": round(exp, 2), "surplus": round(sur, 2)})

    avg_surplus  = round(float(np.mean(monthly_surplus)), 2) if monthly_surplus else 0.0

    # Lean quarter: lowest 3-month average
    if len(monthly_surplus) >= 3:
        lean = min(
            float(np.mean(monthly_surplus[i:i+3]))
            for i in range(len(monthly_surplus) - 2)
        )
    else:
        lean = avg_surplus

    repayment_capacity_val = round(avg_surplus * 0.30, 2)
    lean_repayment         = round(lean * 0.30, 2)
    max_loan               = round(min(repayment_capacity_val, lean_repayment) * loan_tenure_months, 2)

    trend = _trend_slope(monthly_surplus)

    return {
        "lookback_months": lookback_months,
        "loan_tenure_months": loan_tenure_months,
        "monthly_detail": monthly_detail,
        "capacity": {
            "avg_monthly_surplus": avg_surplus,
            "lean_quarter_surplus": round(lean, 2),
            "repayment_capacity_30pct": repayment_capacity_val,
            "lean_repayment_capacity": lean_repayment,
            "suggested_max_monthly_repayment": min(repayment_capacity_val, lean_repayment),
            "suggested_max_loan": max_loan if max_loan > 0 else 0.0,
            "surplus_trend": round(trend, 2),
            "trend_label": "growing" if trend > 50 else "declining" if trend < -50 else "stable",
        },
        "note": (
            f"Based on {len(monthly_income)} months of data. "
            f"Suggested maximum monthly repayment = 30% of lean quarter surplus. "
            f"Max loan = monthly repayment × {loan_tenure_months} months."
        ),
    }
