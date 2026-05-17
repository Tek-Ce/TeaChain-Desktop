"""FastAPI dependencies — DB session and current farmer."""
from uuid import UUID
from typing import AsyncGenerator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.services.auth_service import decode_jwt
from app.models.farmer import Farmer

bearer = HTTPBearer()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_current_farmer(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> Farmer:
    farmer_id = decode_jwt(credentials.credentials)
    if not farmer_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    result = await db.execute(select(Farmer).where(Farmer.id == UUID(farmer_id), Farmer.is_active == True))
    farmer = result.scalar_one_or_none()
    if not farmer:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Farmer not found")
    return farmer
