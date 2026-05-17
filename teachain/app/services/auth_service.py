"""Authentication service — OTP generation, JWT encoding/decoding, PIN hashing."""
import random
import string
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt as _bcrypt

from jose import JWTError, jwt

from app.config import get_settings

settings = get_settings()

# In-memory OTP store: phone -> {otp, expires_at}
_otp_store: dict[str, dict] = {}


def generate_otp() -> str:
    return "".join(random.choices(string.digits, k=6))


def store_otp(phone: str, otp: str) -> None:
    _otp_store[phone] = {
        "otp": otp,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5),
    }


def send_otp(phone: str, otp: str) -> None:
    """Send OTP via Africa's Talking SMS. Falls back to console in dev."""
    print(f"[OTP] {phone} → {otp}")
    try:
        if settings.AT_API_KEY and settings.AT_API_KEY != "sandbox":
            import africastalking
            africastalking.initialize(settings.AT_USERNAME, settings.AT_API_KEY)
            sms = africastalking.SMS
            sms.send(f"Your TeaChain code: {otp}. Expires in 5 min.", [phone])
    except Exception as e:
        print(f"[OTP SMS error] {e}")


def verify_otp(phone: str, otp: str) -> bool:
    record = _otp_store.get(phone)
    if not record:
        return False
    if datetime.now(timezone.utc) > record["expires_at"]:
        _otp_store.pop(phone, None)
        return False
    if record["otp"] != otp:
        return False
    _otp_store.pop(phone, None)
    return True


def create_jwt(farmer_id: str) -> str:
    payload = {
        "sub": str(farmer_id),
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_jwt(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return payload.get("sub")
    except JWTError:
        return None


def hash_pin(pin: str) -> str:
    return _bcrypt.hashpw(pin.encode(), _bcrypt.gensalt()).decode()


def verify_pin(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode(), hashed.encode())
