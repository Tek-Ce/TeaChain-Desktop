"""SMS routes — webhook (public) and unprocessed list (protected)."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.sms_inbox import SmsInbox
from app.services.sms_service import receive_sms

router = APIRouter()


@router.post("/webhook")
async def sms_webhook(
    from_: str = Form(alias="from"),
    text: str = Form(),
    date: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
):
    """Public endpoint — receives SMS from Africa's Talking."""
    try:
        received_at = datetime.fromisoformat(date) if date else datetime.now(timezone.utc)
    except ValueError:
        received_at = datetime.now(timezone.utc)

    inbox = await receive_sms(db, from_, text, received_at)
    return {
        "status": "success",
        "data": {"inbox_id": str(inbox.id), "parsed_type": inbox.parsed_type},
        "message": "SMS received",
    }


@router.get("/unprocessed")
async def list_unprocessed(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(SmsInbox).where(
            SmsInbox.farmer_id == farmer.id,
            SmsInbox.status == "unprocessed",
        ).order_by(SmsInbox.received_at.desc())
    )
    items = result.scalars().all()
    data = [
        {
            "id": str(s.id),
            "sender_number": s.sender_number,
            "message_body": s.message_body,
            "received_at": s.received_at.isoformat() if s.received_at else None,
            "status": s.status,
            "parsed_type": s.parsed_type,
        }
        for s in items
    ]
    return {"status": "success", "data": data, "message": f"{len(data)} unprocessed messages"}
