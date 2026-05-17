"""Profitability routes — monthly and per-field breakdowns."""
from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.field import Field
from app.models.delivery import Delivery, DeliveryAllocation
from app.models.payment import Payment
from app.models.expense import Expense
from app.models.inventory import InputAllocation
from app.models.bonus import BonusPayment

router = APIRouter()


async def _compute_costs(db, farmer_id, conditions_expense, conditions_alloc=None):
    # Wages
    wages_res = await db.execute(
        select(func.sum(Expense.amount)).where(
            *conditions_expense, Expense.category == "wages"
        )
    )
    wage_costs = float(wages_res.scalar() or 0)

    # Pruning
    pruning_res = await db.execute(
        select(func.sum(Expense.amount)).where(
            *conditions_expense, Expense.category == "pruning"
        )
    )
    pruning_costs = float(pruning_res.scalar() or 0)

    # Other
    other_res = await db.execute(
        select(func.sum(Expense.amount)).where(
            *conditions_expense, Expense.category == "other"
        )
    )
    other_costs = float(other_res.scalar() or 0)

    # Input allocations cost
    if conditions_alloc:
        input_res = await db.execute(
            select(func.sum(InputAllocation.cost_attributed)).where(*conditions_alloc)
        )
    else:
        input_res = await db.execute(
            select(func.sum(InputAllocation.cost_attributed))
            .join(Field, InputAllocation.field_id == Field.id)
            .where(Field.farmer_id == farmer_id)
        )
    input_costs = float(input_res.scalar() or 0)

    return wage_costs, input_costs, pruning_costs, other_costs


@router.get("/monthly")
async def monthly_profitability(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    # Income (confirmed payments only)
    income_conditions = [
        Payment.farmer_id == farmer.id,
        Payment.is_active == True,
        Payment.status == "confirmed",
    ]
    if start_date:
        income_conditions.append(Payment.month >= start_date)
    if end_date:
        income_conditions.append(Payment.month <= end_date)

    income_res = await db.execute(
        select(func.sum(Payment.net_pay)).where(and_(*income_conditions))
    )
    total_income = float(income_res.scalar() or 0)

    # Expense conditions
    expense_conditions = [
        Expense.farmer_id == farmer.id,
        Expense.is_active == True,
    ]
    if start_date:
        expense_conditions.append(Expense.date >= start_date)
    if end_date:
        expense_conditions.append(Expense.date <= end_date)

    # Input allocation conditions
    alloc_conditions = [
        Field.farmer_id == farmer.id,
    ]
    if start_date:
        alloc_conditions.append(InputAllocation.date >= start_date)
    if end_date:
        alloc_conditions.append(InputAllocation.date <= end_date)

    wage_costs, input_costs, pruning_costs, other_costs = await _compute_costs(
        db, farmer.id,
        expense_conditions,
        [*alloc_conditions, InputAllocation.field_id == Field.id],
    )

    # Confirmed bonuses in period (attributed by period_end)
    bonus_conds = [
        BonusPayment.farmer_id == farmer.id,
        BonusPayment.is_active == True,
        BonusPayment.status == "confirmed",
    ]
    if start_date:
        bonus_conds.append(BonusPayment.period_end >= start_date)
    if end_date:
        bonus_conds.append(BonusPayment.period_end <= end_date)
    bonus_res = await db.execute(
        select(func.sum(BonusPayment.total_bonus)).where(and_(*bonus_conds))
    )
    total_bonus = float(bonus_res.scalar() or 0)
    total_income_incl_bonus = total_income + total_bonus

    total_costs = wage_costs + input_costs + pruning_costs + other_costs
    profit = total_income_incl_bonus - total_costs
    profit_margin = profit / total_income_incl_bonus if total_income_incl_bonus else 0.0

    # Total kilos
    delivery_conditions = [Delivery.farmer_id == farmer.id, Delivery.is_active == True]
    if start_date:
        delivery_conditions.append(Delivery.date >= start_date)
    if end_date:
        delivery_conditions.append(Delivery.date <= end_date)

    kg_res = await db.execute(
        select(func.sum(Delivery.total_kilos)).where(and_(*delivery_conditions))
    )
    total_kilos = float(kg_res.scalar() or 0)
    cost_per_kilo = total_costs / total_kilos if total_kilos else 0.0

    return {
        "status": "success",
        "data": {
            "total_income": total_income,
            "total_bonus": total_bonus,
            "total_income_incl_bonus": round(total_income_incl_bonus, 2),
            "wage_costs": wage_costs,
            "input_costs": input_costs,
            "pruning_costs": pruning_costs,
            "other_costs": other_costs,
            "total_costs": total_costs,
            "profit": profit,
            "profit_margin": round(profit_margin, 4),
            "total_kilos": total_kilos,
            "cost_per_kilo": round(cost_per_kilo, 4),
        },
        "message": "OK",
    }


@router.get("/per-field")
async def per_field_profitability(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    fields_res = await db.execute(
        select(Field).where(Field.farmer_id == farmer.id, Field.is_active == True)
    )
    fields = fields_res.scalars().all()

    # Total farm kilos for income attribution
    delivery_conditions = [Delivery.farmer_id == farmer.id, Delivery.is_active == True]
    if start_date:
        delivery_conditions.append(Delivery.date >= start_date)
    if end_date:
        delivery_conditions.append(Delivery.date <= end_date)

    total_kg_res = await db.execute(
        select(func.sum(Delivery.total_kilos)).where(and_(*delivery_conditions))
    )
    total_farm_kilos = float(total_kg_res.scalar() or 0)

    # Total confirmed income
    income_conditions = [
        Payment.farmer_id == farmer.id,
        Payment.is_active == True,
        Payment.status == "confirmed",
    ]
    if start_date:
        income_conditions.append(Payment.month >= start_date)
    if end_date:
        income_conditions.append(Payment.month <= end_date)

    income_res = await db.execute(
        select(func.sum(Payment.net_pay)).where(and_(*income_conditions))
    )
    total_income = float(income_res.scalar() or 0)

    # Add confirmed bonuses to total income for proportional attribution
    bonus_conds = [
        BonusPayment.farmer_id == farmer.id,
        BonusPayment.is_active == True,
        BonusPayment.status == "confirmed",
    ]
    if start_date:
        bonus_conds.append(BonusPayment.period_end >= start_date)
    if end_date:
        bonus_conds.append(BonusPayment.period_end <= end_date)
    bonus_res = await db.execute(
        select(func.sum(BonusPayment.total_bonus)).where(and_(*bonus_conds))
    )
    total_income = total_income + float(bonus_res.scalar() or 0)

    result = []
    for field in fields:
        # Field kilos
        alloc_conditions = [
            DeliveryAllocation.field_id == field.id,
            Delivery.is_active == True,
        ]
        if start_date:
            alloc_conditions.append(Delivery.date >= start_date)
        if end_date:
            alloc_conditions.append(Delivery.date <= end_date)

        field_kg_res = await db.execute(
            select(func.sum(DeliveryAllocation.kilos))
            .join(Delivery, DeliveryAllocation.delivery_id == Delivery.id)
            .where(and_(*alloc_conditions))
        )
        field_kilos = float(field_kg_res.scalar() or 0)

        # Income proportional
        income_share = (field_kilos / total_farm_kilos * total_income) if total_farm_kilos else 0.0

        # Field expenses
        exp_conditions = [
            Expense.farmer_id == farmer.id,
            Expense.field_id == field.id,
            Expense.is_active == True,
        ]
        if start_date:
            exp_conditions.append(Expense.date >= start_date)
        if end_date:
            exp_conditions.append(Expense.date <= end_date)

        # Input costs for field
        inp_conditions = [InputAllocation.field_id == field.id]
        if start_date:
            inp_conditions.append(InputAllocation.date >= start_date)
        if end_date:
            inp_conditions.append(InputAllocation.date <= end_date)

        inp_res = await db.execute(
            select(func.sum(InputAllocation.cost_attributed)).where(and_(*inp_conditions))
        )
        field_input_costs = float(inp_res.scalar() or 0)

        exp_res = await db.execute(
            select(func.sum(Expense.amount)).where(and_(*exp_conditions))
        )
        field_expense_costs = float(exp_res.scalar() or 0)

        field_total_costs = field_input_costs + field_expense_costs
        field_profit = income_share - field_total_costs

        result.append({
            "field_id": str(field.id),
            "field_name": field.name,
            "acreage": float(field.acreage),
            "total_kilos": field_kilos,
            "income_attributed": round(income_share, 2),
            "input_costs": round(field_input_costs, 2),
            "expense_costs": round(field_expense_costs, 2),
            "total_costs": round(field_total_costs, 2),
            "profit": round(field_profit, 2),
        })

    return {"status": "success", "data": result, "message": "OK"}


@router.get("/monthly-series")
async def monthly_series(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    field_id: Optional[UUID] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    """Month-by-month income, costs and yield — used for time-series charts."""
    from app.models.delivery import DeliveryAllocation

    # Monthly confirmed income
    inc_conds = [Payment.farmer_id == farmer.id, Payment.is_active == True, Payment.status == "confirmed"]
    if start_date: inc_conds.append(Payment.month >= start_date)
    if end_date:   inc_conds.append(Payment.month <= end_date)
    if factory_id: inc_conds.append(Payment.factory_id == factory_id)

    income_rows = await db.execute(
        select(
            func.date_trunc(text("'month'"), Payment.month).label("m"),
            func.sum(Payment.net_pay).label("income"),
        ).where(and_(*inc_conds)).group_by(text("1")).order_by(text("1"))
    )
    income_by_month = {str(r.m)[:7]: float(r.income) for r in income_rows}

    # Monthly costs (expenses)
    exp_conds = [Expense.farmer_id == farmer.id, Expense.is_active == True]
    if start_date: exp_conds.append(Expense.date >= start_date)
    if end_date:   exp_conds.append(Expense.date <= end_date)
    if field_id:   exp_conds.append(Expense.field_id == field_id)

    cost_rows = await db.execute(
        select(
            func.date_trunc(text("'month'"), Expense.date).label("m"),
            func.sum(Expense.amount).label("costs"),
        ).where(and_(*exp_conds)).group_by(text("1")).order_by(text("1"))
    )
    costs_by_month = {str(r.m)[:7]: float(r.costs) for r in cost_rows}

    # Monthly deliveries (kg)
    del_conds = [Delivery.farmer_id == farmer.id, Delivery.is_active == True]
    if start_date: del_conds.append(Delivery.date >= start_date)
    if end_date:   del_conds.append(Delivery.date <= end_date)
    if factory_id: del_conds.append(Delivery.factory_id == factory_id)

    if field_id:
        kg_rows = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(DeliveryAllocation.kilos).label("kg"),
            )
            .join(DeliveryAllocation, DeliveryAllocation.delivery_id == Delivery.id)
            .where(and_(*del_conds, DeliveryAllocation.field_id == field_id))
            .group_by(text("1")).order_by(text("1"))
        )
    else:
        kg_rows = await db.execute(
            select(
                func.date_trunc(text("'month'"), Delivery.date).label("m"),
                func.sum(Delivery.total_kilos).label("kg"),
            ).where(and_(*del_conds)).group_by(text("1")).order_by(text("1"))
        )
    kg_by_month = {str(r.m)[:7]: float(r.kg) for r in kg_rows}

    # Monthly confirmed bonuses (attributed to period_end month)
    bonus_conds = [
        BonusPayment.farmer_id == farmer.id,
        BonusPayment.is_active == True,
        BonusPayment.status == "confirmed",
    ]
    if start_date: bonus_conds.append(BonusPayment.period_end >= start_date)
    if end_date:   bonus_conds.append(BonusPayment.period_end <= end_date)
    if factory_id: bonus_conds.append(BonusPayment.factory_id == factory_id)
    bonus_rows = await db.execute(
        select(
            func.date_trunc(text("'month'"), BonusPayment.period_end).label("m"),
            func.sum(BonusPayment.total_bonus).label("bonus"),
        ).where(and_(*bonus_conds)).group_by(text("1")).order_by(text("1"))
    )
    bonus_by_month = {str(r.m)[:7]: float(r.bonus) for r in bonus_rows}

    # Merge all months
    all_months = sorted(set(
        list(income_by_month) + list(costs_by_month) + list(kg_by_month) + list(bonus_by_month)
    ))
    series = []
    for m in all_months:
        inc   = income_by_month.get(m, 0.0)
        bonus = bonus_by_month.get(m, 0.0)
        cost  = costs_by_month.get(m, 0.0)
        kg    = kg_by_month.get(m, 0.0)
        series.append({
            "month": m,
            "income": inc,
            "bonus": bonus,
            "total_income": round(inc + bonus, 2),
            "costs": cost,
            "profit": round(inc + bonus - cost, 2),
            "kilos": kg,
        })

    return {"status": "success", "data": series, "message": "OK"}
