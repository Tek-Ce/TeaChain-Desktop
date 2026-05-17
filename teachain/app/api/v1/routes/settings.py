"""Settings routes — per-farmer configuration including annual labour rate."""
import json
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.labour_rate import LabourRate

# Path to ngrok_config.json — same directory as the backend .exe / script
if getattr(sys, "frozen", False):
    _BASE_DIR = os.path.dirname(sys.executable)
else:
    _BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))))

NGROK_CONFIG_PATH = os.path.join(_BASE_DIR, "ngrok_config.json")

router = APIRouter()

DEFAULT_LABOUR_RATE = Decimal("9.00")  # KES per KG — official rate from 2025


# ── Schemas ────────────────────────────────────────────────────────────────────

class LabourRateOut(BaseModel):
    year: int
    rate_kes_per_kg: float
    set_on: Optional[str]
    is_current_year: bool

    class Config:
        from_attributes = True


class LabourRateSet(BaseModel):
    rate_kes_per_kg: float = Field(..., gt=0, le=1000,
                                   description="KES paid per KG of green leaf plucked")


# ── Helpers ────────────────────────────────────────────────────────────────────

async def get_effective_rate(db: AsyncSession, farmer_id) -> Decimal:
    """Return the current-year rate, falling back to most recent, then default."""
    current_year = datetime.now(timezone.utc).year
    result = await db.execute(
        select(LabourRate)
        .where(LabourRate.farmer_id == farmer_id, LabourRate.is_active == True)
        .order_by(LabourRate.effective_year.desc())
    )
    rows = result.scalars().all()
    if not rows:
        return DEFAULT_LABOUR_RATE
    # Prefer exact year match
    for r in rows:
        if r.effective_year == current_year:
            return r.rate_kes_per_kg
    # Fall back to most recent
    return rows[0].rate_kes_per_kg


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.get("/labour-rate/current")
async def get_current_labour_rate(
    db: AsyncSession = Depends(get_db),
    farmer: Farmer = Depends(get_current_farmer),
):
    """Get the effective labour rate for the current year."""
    current_year = datetime.now(timezone.utc).year
    result = await db.execute(
        select(LabourRate)
        .where(LabourRate.farmer_id == farmer.id, LabourRate.is_active == True)
        .order_by(LabourRate.effective_year.desc())
    )
    rows = result.scalars().all()

    # Find current-year entry
    current = next((r for r in rows if r.effective_year == current_year), None)
    fallback = rows[0] if rows else None
    effective = current or fallback

    return {
        "status": "success",
        "data": {
            "current_year": current_year,
            "rate_kes_per_kg": float(effective.rate_kes_per_kg) if effective else float(DEFAULT_LABOUR_RATE),
            "effective_year": effective.effective_year if effective else None,
            "is_current_year": effective.effective_year == current_year if effective else False,
            "set_on": effective.created_at.date().isoformat() if effective else None,
            "can_set_this_year": current is None,
            "default_rate": float(DEFAULT_LABOUR_RATE),
        },
    }


@router.get("/labour-rate/history")
async def get_labour_rate_history(
    db: AsyncSession = Depends(get_db),
    farmer: Farmer = Depends(get_current_farmer),
):
    """List all annual labour rates set by this farmer."""
    current_year = datetime.now(timezone.utc).year
    result = await db.execute(
        select(LabourRate)
        .where(LabourRate.farmer_id == farmer.id, LabourRate.is_active == True)
        .order_by(LabourRate.effective_year.desc())
    )
    rows = result.scalars().all()

    return {
        "status": "success",
        "data": [
            {
                "year": r.effective_year,
                "rate_kes_per_kg": float(r.rate_kes_per_kg),
                "set_on": r.created_at.date().isoformat(),
                "is_current_year": r.effective_year == current_year,
            }
            for r in rows
        ],
    }


@router.post("/labour-rate")
async def set_labour_rate(
    body: LabourRateSet,
    db: AsyncSession = Depends(get_db),
    farmer: Farmer = Depends(get_current_farmer),
):
    """
    Set the labour rate for the current year.
    Only allowed once per calendar year — raises 409 if already set.
    """
    current_year = datetime.now(timezone.utc).year

    existing = await db.execute(
        select(LabourRate).where(
            LabourRate.farmer_id == farmer.id,
            LabourRate.effective_year == current_year,
            LabourRate.is_active == True,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail=f"Labour rate for {current_year} has already been set. "
                   "It can only be updated once per year.",
        )

    rate = LabourRate(
        farmer_id=farmer.id,
        effective_year=current_year,
        rate_kes_per_kg=Decimal(str(body.rate_kes_per_kg)),
    )
    db.add(rate)
    await db.commit()
    await db.refresh(rate)

    return {
        "status": "success",
        "message": f"Labour rate for {current_year} set to KES {body.rate_kes_per_kg:.2f}/KG.",
        "data": {
            "year": rate.effective_year,
            "rate_kes_per_kg": float(rate.rate_kes_per_kg),
            "set_on": rate.created_at.date().isoformat(),
        },
    }


# ── ngrok / SMS Webhook ────────────────────────────────────────────────────────

class NgrokConfigIn(BaseModel):
    authtoken: str = Field(..., min_length=1)
    domain: str = Field(default="")


def _read_ngrok_config() -> dict:
    try:
        if os.path.exists(NGROK_CONFIG_PATH):
            with open(NGROK_CONFIG_PATH, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _write_ngrok_config(data: dict):
    with open(NGROK_CONFIG_PATH, "w") as f:
        json.dump(data, f, indent=2)


async def _get_ngrok_tunnel_url() -> Optional[str]:
    """Query ngrok's local management API for the active tunnel URL."""
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get("http://127.0.0.1:4040/api/tunnels")
            tunnels = resp.json().get("tunnels", [])
            for t in tunnels:
                if t.get("proto") == "https":
                    return t.get("public_url")
            if tunnels:
                return tunnels[0].get("public_url")
    except Exception:
        pass
    return None


@router.get("/ngrok")
async def get_ngrok_config(farmer: Farmer = Depends(get_current_farmer)):
    """Return current ngrok config and live tunnel status."""
    config = _read_ngrok_config()
    tunnel_url = await _get_ngrok_tunnel_url()

    authtoken = config.get("authtoken", "")
    domain = config.get("domain", "")

    webhook_url = None
    if tunnel_url:
        webhook_url = tunnel_url.rstrip("/") + "/api/v1/sms/webhook"
    elif domain:
        webhook_url = f"https://{domain}/api/v1/sms/webhook"

    return {
        "status": "success",
        "data": {
            "configured": bool(authtoken),
            # Mask the token — only show last 6 chars
            "authtoken_hint": ("..." + authtoken[-6:]) if len(authtoken) > 6 else ("*" * len(authtoken)),
            "domain": domain,
            "tunnel_active": tunnel_url is not None,
            "tunnel_url": tunnel_url,
            "webhook_url": webhook_url,
        },
    }


@router.post("/ngrok")
async def save_ngrok_config(
    body: NgrokConfigIn,
    farmer: Farmer = Depends(get_current_farmer),
):
    """Save ngrok authtoken and domain. Takes effect on next app restart."""
    _write_ngrok_config({
        "authtoken": body.authtoken.strip(),
        "domain": body.domain.strip(),
    })
    return {
        "status": "success",
        "message": "ngrok config saved. Restart TeaChain to activate the SMS tunnel.",
    }


@router.delete("/ngrok")
async def clear_ngrok_config(farmer: Farmer = Depends(get_current_farmer)):
    """Remove ngrok config (disables SMS tunnel on next restart)."""
    _write_ngrok_config({})
    return {"status": "success", "message": "ngrok config cleared."}
