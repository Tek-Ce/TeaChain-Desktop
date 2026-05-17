"""Payment routes — full lifecycle from creation to approval."""
from uuid import UUID
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, text

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.models.payment import Payment, PaymentDeduction
from app.schemas.payment import PaymentCreate, DeductionUpdate

router = APIRouter()


def _serialize(p: Payment, deductions=None) -> dict:
    data = {
        "id": str(p.id),
        "factory_id": str(p.factory_id),
        "month": str(p.month),
        "gross_pay": float(p.gross_pay),
        "net_pay": float(p.net_pay),
        "status": p.status,
        "source": p.source,
        "confirmed_at": p.confirmed_at.isoformat() if p.confirmed_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    if deductions is not None:
        data["deductions"] = [
            {
                "id": str(d.id),
                "name": d.name,
                "amount": float(d.amount),
                "is_fixed": d.is_fixed,
                "farmer_approved": d.farmer_approved,
            }
            for d in deductions
        ]
    return data


@router.post("/", status_code=201)
async def create_payment(
    body: PaymentCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Factory).where(Factory.id == body.factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    if not res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Factory not found")

    confirmed_at = datetime.now(timezone.utc) if body.status == "confirmed" else None
    payment = Payment(
        farmer_id=farmer.id,
        factory_id=body.factory_id,
        month=body.month,
        gross_pay=body.gross_pay,
        net_pay=body.net_pay,
        status=body.status,
        source="manual",
        confirmed_at=confirmed_at,
    )
    db.add(payment)
    await db.flush()

    for ded in body.deductions:
        db.add(PaymentDeduction(
            payment_id=payment.id,
            name=ded.name,
            amount=ded.amount,
            is_fixed=ded.is_fixed,
            farmer_approved=body.status == "confirmed",
        ))

    await db.commit()
    await db.refresh(payment)
    return {"status": "success", "data": _serialize(payment), "message": "Payment created"}


@router.get("/pending")
async def list_pending(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Payment).where(
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
            Payment.status == "pending",
        ).order_by(Payment.month.desc())
    )
    payments = result.scalars().all()
    return {"status": "success", "data": [_serialize(p) for p in payments], "message": "OK"}


@router.get("/monthly")
async def monthly_income(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    conditions = [
        Payment.farmer_id == farmer.id,
        Payment.is_active == True,
        Payment.status == "confirmed",
    ]
    if start_date:
        conditions.append(Payment.month >= start_date)
    if end_date:
        conditions.append(Payment.month <= end_date)

    result = await db.execute(
        select(
            func.date_trunc(text("'month'"), Payment.month).label("month"),
            func.sum(Payment.net_pay).label("total_net"),
        )
        .where(and_(*conditions))
        .group_by(text("1"))
        .order_by(text("1"))
    )
    data = [{"month": str(r.month)[:7], "total_net_pay": float(r.total_net)} for r in result]
    return {"status": "success", "data": data, "message": "OK"}


@router.get("/factory-comparison")
async def factory_comparison(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(
            Payment.factory_id,
            func.sum(Payment.gross_pay).label("total_gross"),
            func.sum(Payment.net_pay).label("total_net"),
        )
        .where(
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
            Payment.status == "confirmed",
        )
        .group_by(Payment.factory_id)
    )
    rows = result.all()
    data = []
    for row in rows:
        factory_res = await db.execute(select(Factory).where(Factory.id == row.factory_id))
        factory = factory_res.scalar_one_or_none()
        total_deductions = float(row.total_gross) - float(row.total_net)
        deduction_ratio = total_deductions / float(row.total_gross) if row.total_gross else 0
        data.append({
            "factory_id": str(row.factory_id),
            "factory_name": factory.name if factory else "Unknown",
            "total_gross": float(row.total_gross),
            "total_net": float(row.total_net),
            "total_deductions": total_deductions,
            "deduction_ratio": round(deduction_ratio, 4),
        })
    return {"status": "success", "data": data, "message": "OK"}


@router.get("/")
async def list_payments(
    month: Optional[date] = Query(None),
    factory_id: Optional[UUID] = Query(None),
    status: Optional[str] = Query(None),
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Payment.farmer_id == farmer.id, Payment.is_active == True]
    if month:
        conditions.append(Payment.month == month)
    if factory_id:
        conditions.append(Payment.factory_id == factory_id)
    if status:
        conditions.append(Payment.status == status)

    result = await db.execute(
        select(Payment).where(and_(*conditions)).order_by(Payment.month.desc())
    )
    payments = result.scalars().all()
    # Load deductions for each payment
    serialized = []
    for p in payments:
        ded_res = await db.execute(
            select(PaymentDeduction).where(PaymentDeduction.payment_id == p.id)
        )
        serialized.append(_serialize(p, ded_res.scalars().all()))
    return {
        "status": "success",
        "data": serialized,
        "message": f"{len(payments)} payments found",
    }


@router.put("/{payment_id}")
async def update_payment(
    payment_id: UUID,
    body: PaymentCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
        )
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    payment.month = body.month
    payment.gross_pay = body.gross_pay
    payment.net_pay = body.net_pay
    payment.factory_id = body.factory_id
    await db.commit()
    await db.refresh(payment)
    return {"status": "success", "data": _serialize(payment), "message": "Payment updated"}


@router.delete("/{payment_id}")
async def delete_payment(
    payment_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
        )
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    payment.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Payment deleted"}


@router.put("/{payment_id}/deductions")
async def update_deductions(
    payment_id: UUID,
    body: list[dict],
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
        )
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    for item in body:
        ded_id = item.get("id")
        amount = item.get("amount")
        if ded_id and amount is not None:
            ded_res = await db.execute(
                select(PaymentDeduction).where(PaymentDeduction.id == UUID(ded_id), PaymentDeduction.payment_id == payment_id)
            )
            ded = ded_res.scalar_one_or_none()
            if ded:
                ded.amount = Decimal(str(amount))

    await db.commit()
    return {"status": "success", "data": None, "message": "Deductions updated"}


@router.put("/{payment_id}/approve")
async def approve_payment(
    payment_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Payment).where(
            Payment.id == payment_id,
            Payment.farmer_id == farmer.id,
            Payment.is_active == True,
        )
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    # Load deductions, mark approved
    ded_res = await db.execute(
        select(PaymentDeduction).where(PaymentDeduction.payment_id == payment_id)
    )
    deductions = ded_res.scalars().all()
    total_deductions = sum(d.amount for d in deductions)
    for d in deductions:
        d.farmer_approved = True

    payment.status = "confirmed"
    payment.net_pay = payment.gross_pay - total_deductions
    payment.confirmed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(payment)
    return {
        "status": "success",
        "data": _serialize(payment, deductions),
        "message": "Payment approved and confirmed",
    }
