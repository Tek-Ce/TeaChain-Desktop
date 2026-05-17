"""SMS ingestion service — parse incoming SMS into deliveries and payments."""
import re
from datetime import datetime, date, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.factory import Factory
from app.models.delivery import Delivery
from app.models.payment import Payment, PaymentDeduction
from app.models.sms_inbox import SmsInbox

DELIVERY_KEYWORDS = {"kg", "kilos", "delivery", "delivered", "received"}
PAYMENT_KEYWORDS = {"gross", "payment", "pay", "levy", "deduction", "net"}


def _extract_kilos(text: str) -> Decimal | None:
    m = re.search(r"(\d+\.?\d*)\s*kg", text, re.IGNORECASE)
    if m:
        try:
            return Decimal(m.group(1))
        except InvalidOperation:
            return None
    return None


def _extract_date(text: str) -> date:
    patterns = [
        r"(\d{2})[/\-](\d{2})[/\-](\d{4})",
        r"(\d{4})[/\-](\d{2})[/\-](\d{2})",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            groups = m.groups()
            try:
                if len(groups[0]) == 4:
                    return date(int(groups[0]), int(groups[1]), int(groups[2]))
                else:
                    return date(int(groups[2]), int(groups[1]), int(groups[0]))
            except (ValueError, IndexError):
                pass
    return date.today()


def _extract_kes_amounts(text: str) -> list[Decimal]:
    amounts = []
    for m in re.finditer(r"KES\s*([\d,]+\.?\d*)", text, re.IGNORECASE):
        try:
            amounts.append(Decimal(m.group(1).replace(",", "")))
        except InvalidOperation:
            pass
    return amounts


def _extract_named_deductions(text: str) -> list[dict]:
    deductions = []
    patterns = [
        r"(Road\s+Levy|Coop(?:erative)?|Transport|Insurance|Development\s+Levy)[:\s]+KES\s*([\d,]+\.?\d*)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            try:
                deductions.append({
                    "name": m.group(1).strip(),
                    "amount": Decimal(m.group(2).replace(",", "")),
                })
            except InvalidOperation:
                pass
    return deductions


def _is_delivery(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in DELIVERY_KEYWORDS)


def _is_payment(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in PAYMENT_KEYWORDS)


async def receive_sms(
    db: AsyncSession,
    sender_number: str,
    message_body: str,
    received_at: datetime,
) -> SmsInbox:
    # Normalize sender number
    sender_clean = sender_number.strip()

    # Find factory by sms_sender_number (search ALL farmers' factories)
    result = await db.execute(
        select(Factory).where(Factory.sms_sender_number == sender_clean, Factory.is_active == True)
    )
    factory = result.scalar_one_or_none()

    if factory is None:
        inbox = SmsInbox(
            farmer_id=None,
            sender_number=sender_clean,
            message_body=message_body,
            received_at=received_at,
            status="unprocessed",
            parsed_type="unknown",
        )
        db.add(inbox)
        await db.commit()
        await db.refresh(inbox)
        return inbox

    farmer_id = factory.farmer_id
    try:
        if _is_delivery(message_body):
            kilos = _extract_kilos(message_body)
            if kilos is None:
                raise ValueError("Could not extract kilos")
            delivery_date = _extract_date(message_body)
            delivery = Delivery(
                farmer_id=farmer_id,
                factory_id=factory.id,
                date=delivery_date,
                total_kilos=kilos,
                source="auto_sms",
                raw_sms=message_body,
            )
            db.add(delivery)

            inbox = SmsInbox(
                farmer_id=farmer_id,
                sender_number=sender_clean,
                message_body=message_body,
                received_at=received_at,
                status="processed",
                parsed_type="delivery",
                processed_at=datetime.now(timezone.utc),
            )
            db.add(inbox)
            await db.commit()
            await db.refresh(inbox)
            return inbox

        elif _is_payment(message_body):
            amounts = _extract_kes_amounts(message_body)
            gross_pay = amounts[0] if amounts else Decimal("0")
            net_pay = amounts[-1] if len(amounts) >= 2 else gross_pay

            # Use current month as payment month
            today = date.today()
            payment_month = date(today.year, today.month, 1)

            payment = Payment(
                farmer_id=farmer_id,
                factory_id=factory.id,
                month=payment_month,
                gross_pay=gross_pay,
                net_pay=net_pay,
                source="auto_sms",
                status="pending",
                raw_sms=message_body,
            )
            db.add(payment)
            await db.flush()

            deductions = _extract_named_deductions(message_body)
            for ded in deductions:
                pd = PaymentDeduction(
                    payment_id=payment.id,
                    name=ded["name"],
                    amount=ded["amount"],
                    is_fixed=False,
                    farmer_approved=False,
                )
                db.add(pd)

            inbox = SmsInbox(
                farmer_id=farmer_id,
                sender_number=sender_clean,
                message_body=message_body,
                received_at=received_at,
                status="processed",
                parsed_type="payment",
                processed_at=datetime.now(timezone.utc),
            )
            db.add(inbox)
            await db.commit()
            await db.refresh(inbox)
            return inbox

        else:
            # Could not classify
            inbox = SmsInbox(
                farmer_id=farmer_id,
                sender_number=sender_clean,
                message_body=message_body,
                received_at=received_at,
                status="unprocessed",
                parsed_type="unknown",
            )
            db.add(inbox)
            await db.commit()
            await db.refresh(inbox)
            return inbox

    except Exception:
        inbox = SmsInbox(
            farmer_id=farmer_id,
            sender_number=sender_clean,
            message_body=message_body,
            received_at=received_at,
            status="failed",
            parsed_type=None,
        )
        db.add(inbox)
        await db.commit()
        await db.refresh(inbox)
        return inbox
