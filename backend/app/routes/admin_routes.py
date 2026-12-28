from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..database import get_db
from ..models import Collector, User, UserRole
from ..schemas import MessageResponse, UserOut

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/pending/collectors", response_model=List[UserOut])
def pending_collectors(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return (
        db.query(User)
        .filter(User.role == UserRole.COLLECTOR.value, User.is_approved.is_(False))
        .order_by(User.created_at.desc())
        .all()
    )


@router.get("/pending/house-owners", response_model=List[UserOut])
def pending_house_owners(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return (
        db.query(User)
        .filter(User.role == UserRole.HOUSE_OWNER.value, User.is_approved.is_(False))
        .order_by(User.created_at.desc())
        .all()
    )


@router.get("/users", response_model=List[UserOut])
def all_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.query(User).order_by(User.created_at.desc()).all()


def _approve(user_id: int, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role == UserRole.ADMIN.value:
        raise HTTPException(status_code=400, detail="Cannot modify admin")
    user.is_approved = True
    if user.role == UserRole.COLLECTOR.value and user.collector_profile:
        user.collector_profile.is_approved = True
    db.commit()
    db.refresh(user)
    return user


@router.post("/approve/{user_id}", response_model=UserOut)
def approve_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _approve(user_id, db)


@router.post("/reject/{user_id}", response_model=MessageResponse)
def reject_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.role == UserRole.ADMIN.value:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
    return MessageResponse(message="User rejected and removed")


@router.post("/suspend/{user_id}", response_model=UserOut)
def suspend_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user or user.role == UserRole.ADMIN.value:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = not user.is_active
    db.commit()
    db.refresh(user)
    return user


@router.get("/stats")
def stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {
        "pending_collectors": db.query(User).filter(
            User.role == UserRole.COLLECTOR.value, User.is_approved.is_(False)
        ).count(),
        "pending_house_owners": db.query(User).filter(
            User.role == UserRole.HOUSE_OWNER.value, User.is_approved.is_(False)
        ).count(),
        "approved_collectors": db.query(User).filter(
            User.role == UserRole.COLLECTOR.value, User.is_approved.is_(True)
        ).count(),
        "approved_house_owners": db.query(User).filter(
            User.role == UserRole.HOUSE_OWNER.value, User.is_approved.is_(True)
        ).count(),
    }