"""Expense routes — create, list, update, soft delete."""
from uuid import UUID
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.expense import Expense
from app.schemas.expense import ExpenseCreate

router = APIRouter()

ACTIVITY_LINKED_CATEGORIES = {"pruning", "fertilizer"}


def _serialize(e: Expense) -> dict:
    return {
        "id": str(e.id),
        "category": e.category,
        "subcategory": e.subcategory,
        "amount": float(e.amount),
        "description": e.description,
        "field_id": str(e.field_id) if e.field_id else None,
        "date": str(e.date),
        "is_activity_linked": e.is_activity_linked,
        "is_active": e.is_active,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


@router.post("/", status_code=201)
async def create_expense(
    body: ExpenseCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    is_activity_linked = body.category.lower() in ACTIVITY_LINKED_CATEGORIES
    expense = Expense(
        farmer_id=farmer.id,
        field_id=body.field_id,
        category=body.category,
        subcategory=body.subcategory,
        amount=body.amount,
        description=body.description,
        date=body.date,
        is_activity_linked=is_activity_linked,
    )
    db.add(expense)
    await db.commit()
    await db.refresh(expense)
    return {"status": "success", "data": _serialize(expense), "message": "Expense created"}


@router.get("/")
async def list_expenses(
    category: Optional[str] = Query(None),
    field_id: Optional[UUID] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    is_activity_linked: Optional[bool] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Expense.farmer_id == farmer.id, Expense.is_active == True]
    if category:
        conditions.append(Expense.category == category)
    if field_id:
        conditions.append(Expense.field_id == field_id)
    if start_date:
        conditions.append(Expense.date >= start_date)
    if end_date:
        conditions.append(Expense.date <= end_date)
    if is_activity_linked is not None:
        conditions.append(Expense.is_activity_linked == is_activity_linked)

    result = await db.execute(
        select(Expense).where(and_(*conditions)).order_by(Expense.date.desc())
    )
    expenses = result.scalars().all()
    return {
        "status": "success",
        "data": [_serialize(e) for e in expenses],
        "message": f"{len(expenses)} expenses found",
    }


@router.put("/{expense_id}")
async def update_expense(
    expense_id: UUID,
    body: ExpenseCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Expense).where(
            Expense.id == expense_id,
            Expense.farmer_id == farmer.id,
            Expense.is_active == True,
        )
    )
    expense = result.scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    expense.category = body.category
    expense.subcategory = body.subcategory
    expense.amount = body.amount
    expense.description = body.description
    expense.field_id = body.field_id
    expense.date = body.date
    expense.is_activity_linked = body.category.lower() in ACTIVITY_LINKED_CATEGORIES
    await db.commit()
    await db.refresh(expense)
    return {"status": "success", "data": _serialize(expense), "message": "Expense updated"}


@router.delete("/{expense_id}")
async def delete_expense(
    expense_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Expense).where(
            Expense.id == expense_id,
            Expense.farmer_id == farmer.id,
            Expense.is_active == True,
        )
    )
    expense = result.scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    expense.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Expense deleted"}
