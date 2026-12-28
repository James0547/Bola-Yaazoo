from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import House, Schedule, User, UserRole
from ..schemas import MessageResponse, ScheduleIn, ScheduleOut

router = APIRouter(prefix="/api/schedules", tags=["schedules"])

VALID_DAYS = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}


def _clean_days(raw: str) -> str:
    days = {d.strip().lower() for d in raw.split(",") if d.strip()}
    bad = days - VALID_DAYS
    if bad:
        raise HTTPException(status_code=400, detail=f"Invalid days: {sorted(bad)}")
    order = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    return ",".join(d for d in order if d in days)


@router.get("/my", response_model=Optional[ScheduleOut])
def my_schedule(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")
    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        return None
    return db.query(Schedule).filter(Schedule.house_id == house.id).first()


@router.post("/my", response_model=ScheduleOut)
def set_schedule(
    payload: ScheduleIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")
    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        raise HTTPException(status_code=404, detail="No house on file")

    days = _clean_days(payload.days)
    existing = db.query(Schedule).filter(Schedule.house_id == house.id).first()
    if existing:
        existing.days = days
        existing.is_active = payload.is_active
        db.commit()
        db.refresh(existing)
        return existing

    s = Schedule(house_id=house.id, days=days, is_active=payload.is_active)
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@router.delete("/my", response_model=MessageResponse)
def delete_schedule(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")
    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        raise HTTPException(status_code=404, detail="No house on file")
    s = db.query(Schedule).filter(Schedule.house_id == house.id).first()
    if s:
        db.delete(s)
        db.commit()
    return MessageResponse(message="Schedule removed")