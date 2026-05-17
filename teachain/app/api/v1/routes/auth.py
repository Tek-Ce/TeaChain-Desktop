"""Auth routes — PIN login (active) + OTP login (commented out, ready for production)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.schemas.auth import FarmerCreate, FarmerResponse, OTPRequest, OTPVerify
from app.services.auth_service import (
    generate_otp, store_otp, send_otp, verify_otp, create_jwt,
    hash_pin, verify_pin,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# PIN-based auth (active — no SMS required)
# ---------------------------------------------------------------------------

class PinRegister(BaseModel):
    name: str
    phone: str
    pin: str  # 4-6 digits
    location: str | None = None


class PinLogin(BaseModel):
    phone: str
    pin: str


class SetPin(BaseModel):
    pin: str


@router.post("/register", response_model=dict)
async def register(data: PinRegister, db: AsyncSession = Depends(get_db)):
    """Register a new farmer with phone + PIN. PIN is bcrypt-hashed before storage."""
    if len(data.pin) < 4 or not data.pin.isdigit():
        raise HTTPException(status_code=400, detail="PIN must be 4-6 digits")
    result = await db.execute(select(Farmer).where(Farmer.phone == data.phone))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Phone already registered")
    farmer = Farmer(
        name=data.name,
        phone=data.phone,
        location=data.location,
        pin_hash=hash_pin(data.pin),
    )
    db.add(farmer)
    await db.commit()
    await db.refresh(farmer)
    token = create_jwt(str(farmer.id))
    return {
        "status": "success",
        "data": {
            "access_token": token,
            "token_type": "bearer",
            "farmer": FarmerResponse.model_validate(farmer).model_dump(mode="json"),
        },
        "message": "Registered and logged in",
    }


@router.post("/login", response_model=dict)
async def login(data: PinLogin, db: AsyncSession = Depends(get_db)):
    """Login with phone number + PIN."""
    result = await db.execute(
        select(Farmer).where(Farmer.phone == data.phone, Farmer.is_active == True)
    )
    farmer = result.scalar_one_or_none()
    if not farmer:
        raise HTTPException(status_code=401, detail="Phone not registered")
    if not farmer.pin_hash or not verify_pin(data.pin, farmer.pin_hash):
        raise HTTPException(status_code=401, detail="Incorrect PIN")
    token = create_jwt(str(farmer.id))
    return {
        "status": "success",
        "data": {
            "access_token": token,
            "token_type": "bearer",
            "farmer": FarmerResponse.model_validate(farmer).model_dump(mode="json"),
        },
        "message": "Login successful",
    }


@router.put("/set-pin", response_model=dict)
async def set_pin(data: SetPin, farmer: Farmer = Depends(get_current_farmer), db: AsyncSession = Depends(get_db)):
    """Change PIN while logged in."""
    if len(data.pin) < 4 or not data.pin.isdigit():
        raise HTTPException(status_code=400, detail="PIN must be 4-6 digits")
    farmer.pin_hash = hash_pin(data.pin)
    await db.commit()
    return {"status": "success", "data": None, "message": "PIN updated"}


# ---------------------------------------------------------------------------
# OTP-based auth (commented out — enable when Africa's Talking is configured)
# ---------------------------------------------------------------------------

# @router.post("/request-otp", response_model=dict)
# async def request_otp(data: OTPRequest, db: AsyncSession = Depends(get_db)):
#     result = await db.execute(select(Farmer).where(Farmer.phone == data.phone, Farmer.is_active == True))
#     if not result.scalar_one_or_none():
#         raise HTTPException(status_code=404, detail="Phone not found")
#     otp = generate_otp()
#     store_otp(data.phone, otp)
#     send_otp(data.phone, otp)  # requires AT_API_KEY in .env
#     return {"status": "success", "data": None, "message": "OTP sent"}
#
#
# @router.post("/verify-otp", response_model=dict)
# async def verify_otp_route(data: OTPVerify, db: AsyncSession = Depends(get_db)):
#     if not verify_otp(data.phone, data.otp):
#         raise HTTPException(status_code=401, detail="Invalid or expired OTP")
#     result = await db.execute(select(Farmer).where(Farmer.phone == data.phone, Farmer.is_active == True))
#     farmer = result.scalar_one_or_none()
#     if not farmer:
#         raise HTTPException(status_code=404, detail="Farmer not found")
#     token = create_jwt(str(farmer.id))
#     return {
#         "status": "success",
#         "data": {
#             "access_token": token,
#             "token_type": "bearer",
#             "farmer": FarmerResponse.model_validate(farmer).model_dump(mode="json"),
#         },
#         "message": "Login successful",
#     }


# ---------------------------------------------------------------------------
# Shared protected routes
# ---------------------------------------------------------------------------

@router.get("/me", response_model=dict)
async def me(farmer: Farmer = Depends(get_current_farmer)):
    return {"status": "success", "data": FarmerResponse.model_validate(farmer).model_dump(mode="json"), "message": "OK"}


@router.put("/profile", response_model=dict)
async def update_profile(
    data: FarmerCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    farmer.name = data.name
    farmer.location = data.location
    await db.commit()
    await db.refresh(farmer)
    return {"status": "success", "data": FarmerResponse.model_validate(farmer).model_dump(mode="json"), "message": "Updated"}
