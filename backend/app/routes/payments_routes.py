from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin
from ..database import get_db
from ..models import Collection, House, Payment, Rating, User, UserRole
from ..schemas import (
    CollectorStatsOut,
    MessageResponse,
    PaymentCreateIn,
    PaymentOut,
    RatingCreateIn,
    RatingOut,
)

router = APIRouter(prefix="/api/payments", tags=["payments"])


def _enrich_payment(p: Payment) -> PaymentOut:
    out = PaymentOut.model_validate(p)
    if p.house:
        out.house_number = p.house.house_number
    if p.collection and p.collection.collector:
        out.collector_name = p.collection.collector.full_name
        cp = p.collection.collector.collector_profile
        if cp:
            out.tricycle_number = cp.tricycle_number
    return out


# ---------- Payments ----------
@router.post("", response_model=PaymentOut, status_code=201)
def create_payment(
    payload: PaymentCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    if payload.method not in ("cash", "momo", "card"):
        raise HTTPException(status_code=400, detail="method must be cash, momo or card")

    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        raise HTTPException(status_code=404, detail="No house on file")

    collection = None
    if payload.collection_id:
        collection = db.query(Collection).filter(Collection.id == payload.collection_id).first()
        if not collection or collection.house_id != house.id:
            raise HTTPException(status_code=403, detail="Not your collection")

    p = Payment(
        house_id=house.id,
        collection_id=payload.collection_id,
        amount=payload.amount,
        method=payload.method,
        reference=payload.reference,
        recorded_by=user.id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _enrich_payment(p)


@router.get("/my", response_model=List[PaymentOut])
def my_payments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        return []
    rows = (
        db.query(Payment)
        .filter(Payment.house_id == house.id)
        .order_by(Payment.paid_at.desc())
        .all()
    )
    return [_enrich_payment(p) for p in rows]


@router.get("/admin/all", response_model=List[PaymentOut])
def all_payments(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Payment).order_by(Payment.paid_at.desc()).limit(200).all()
    return [_enrich_payment(p) for p in rows]


@router.get("/admin/total")
def total_revenue(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from sqlalchemy import func
    total = db.query(func.coalesce(func.sum(Payment.amount), 0)).scalar()
    count = db.query(Payment).count()
    return {"total": float(total), "count": count}


# ---------- Ratings ----------
@router.post("/ratings", response_model=RatingOut, status_code=201)
def rate_collection(
    payload: RatingCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="Only house owners can rate")
    if not (1 <= payload.stars <= 5):
        raise HTTPException(status_code=400, detail="stars must be 1–5")

    c = db.query(Collection).filter(Collection.id == payload.collection_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Collection not found")
    if not c.house or c.house.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not your collection")
    if c.status != "collected" or not c.collector_id:
        raise HTTPException(status_code=400, detail="Collection not completed")
    if db.query(Rating).filter(Rating.collection_id == c.id).first():
        raise HTTPException(status_code=400, detail="Already rated")

    r = Rating(
        collection_id=c.id,
        collector_id=c.collector_id,
        house_owner_id=user.id,
        stars=payload.stars,
        comment=payload.comment,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.get("/ratings/collection/{collection_id}", response_model=Optional[RatingOut])
def get_rating(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Rating).filter(Rating.collection_id == collection_id).first()


@router.get("/ratings/collector/{collector_id}", response_model=CollectorStatsOut)
def collector_stats(collector_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import func
    avg = db.query(func.avg(Rating.stars)).filter(Rating.collector_id == collector_id).scalar()
    count = db.query(Rating).filter(Rating.collector_id == collector_id).count()
    completed = db.query(Collection).filter(
        Collection.collector_id == collector_id,
        Collection.status == "collected",
    ).count()
    return CollectorStatsOut(
        collector_id=collector_id,
        average_stars=round(float(avg), 2) if avg else 0.0,
        total_ratings=count,
        total_collections=completed,
    )