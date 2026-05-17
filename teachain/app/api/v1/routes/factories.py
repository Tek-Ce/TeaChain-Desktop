"""Factory routes — full CRUD scoped to farmer."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.dependencies import get_db, get_current_farmer
from app.models.farmer import Farmer
from app.models.factory import Factory
from app.schemas.factory import FactoryCreate, FactoryResponse

router = APIRouter()


@router.post("/", status_code=201)
async def create_factory(
    body: FactoryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    factory = Factory(
        farmer_id=farmer.id,
        name=body.name,
        sms_sender_number=body.sms_sender_number,
        location=body.location,
    )
    db.add(factory)
    await db.commit()
    await db.refresh(factory)
    return {"status": "success", "data": FactoryResponse.model_validate(factory), "message": "Factory created"}


@router.get("/")
async def list_factories(
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Factory).where(Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factories = result.scalars().all()
    return {
        "status": "success",
        "data": [FactoryResponse.model_validate(f) for f in factories],
        "message": f"{len(factories)} factories found",
    }


@router.get("/{factory_id}")
async def get_factory(
    factory_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Factory).where(Factory.id == factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factory = result.scalar_one_or_none()
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    return {"status": "success", "data": FactoryResponse.model_validate(factory), "message": "OK"}


@router.put("/{factory_id}")
async def update_factory(
    factory_id: UUID,
    body: FactoryCreate,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Factory).where(Factory.id == factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factory = result.scalar_one_or_none()
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    factory.name = body.name
    factory.sms_sender_number = body.sms_sender_number
    factory.location = body.location
    await db.commit()
    await db.refresh(factory)
    return {"status": "success", "data": FactoryResponse.model_validate(factory), "message": "Factory updated"}


@router.delete("/{factory_id}")
async def delete_factory(
    factory_id: UUID,
    farmer: Farmer = Depends(get_current_farmer),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Factory).where(Factory.id == factory_id, Factory.farmer_id == farmer.id, Factory.is_active == True)
    )
    factory = result.scalar_one_or_none()
    if not factory:
        raise HTTPException(status_code=404, detail="Factory not found")
    factory.is_active = False
    await db.commit()
    return {"status": "success", "data": None, "message": "Factory deleted"}
