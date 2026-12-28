from datetime import datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_approved
from ..database import get_db
from ..models import Collection, CollectionStatus, Collector, House, User, UserRole
from ..notifications import notify_collected, notify_new_request, notify_on_the_way
from ..schemas import (
    CollectionOut,
    CollectorLocationIn,
    ConfirmCollectionIn,
    MessageResponse,
    RequestCollectionIn,
)

router = APIRouter(prefix="/api/collections", tags=["collections"])

MISSED_AFTER_HOURS = 2


def haversine_km(lat1, lng1, lat2, lng2) -> Optional[float]:
    if None in (lat1, lng1, lat2, lng2):
        return None
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return round(2 * R * asin(sqrt(a)), 2)


def _auto_miss_stale(db: Session) -> None:
    cutoff = datetime.utcnow() - timedelta(hours=MISSED_AFTER_HOURS)
    stale = (
        db.query(Collection)
        .filter(
            Collection.status == CollectionStatus.ON_THE_WAY.value,
            Collection.accepted_date.isnot(None),
            Collection.accepted_date < cutoff,
            Collection.collected_date.is_(None),
        )
        .all()
    )
    if stale:
        for c in stale:
            c.status = CollectionStatus.MISSED.value
        db.commit()


def _enrich(c, viewer, collector_lat=None, collector_lng=None):
    out = CollectionOut.model_validate(c)
    if c.house:
        out.house_number = c.house.house_number
        out.region = c.house.region
        out.location = c.house.location
        out.landmark = c.house.landmark
        if c.house.owner:
            out.owner_name = c.house.owner.full_name
            out.owner_phone = c.house.owner.phone
        if viewer.role == UserRole.COLLECTOR.value and collector_lat is not None:
            out.distance_km = haversine_km(
                collector_lat, collector_lng,
                c.request_lat or c.house.gps_lat,
                c.request_lng or c.house.gps_lng,
            )
    if c.collector:
        out.collector_name = c.collector.full_name
        out.collector_phone = c.collector.phone
        cp = c.collector.collector_profile
        if cp:
            out.tricycle_number = cp.tricycle_number
            out.tricycle_colour = cp.tricycle_colour
    return out


def _get_house_for_owner(db, owner_id):
    house = db.query(House).filter(House.owner_id == owner_id).first()
    if not house:
        raise HTTPException(status_code=404, detail="No house on file for this owner")
    return house


@router.post("/request", response_model=CollectionOut, status_code=201)
def request_collection(
    payload: RequestCollectionIn,
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="Only house owners can request collection")

    house = _get_house_for_owner(db, user.id)

    active = (
        db.query(Collection)
        .filter(
            Collection.house_id == house.id,
            Collection.status.in_([
                CollectionStatus.WAITING.value,
                CollectionStatus.ON_THE_WAY.value,
            ]),
        )
        .first()
    )
    if active:
        raise HTTPException(
            status_code=400,
            detail=f"You already have an active request ({active.status}). Please wait.",
        )

    c = Collection(
        house_id=house.id,
        status=CollectionStatus.WAITING.value,
        request_lat=payload.lat or house.gps_lat,
        request_lng=payload.lng or house.gps_lng,
    )
    db.add(c)
    if payload.lat and payload.lng:
        house.gps_lat, house.gps_lng = payload.lat, payload.lng
    db.commit()
    db.refresh(c)

    collectors = (
        db.query(User)
        .filter(User.role == UserRole.COLLECTOR.value, User.is_approved.is_(True))
        .all()
    )
    for col in collectors:
        try:
            notify_new_request(col.phone, house.house_number, house.location, db)
        except Exception as e:
            print(f"[notify] failed for {col.phone}: {e}")

    return _enrich(c, user)


@router.get("/my", response_model=List[CollectionOut])
def my_collections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")
    house = _get_house_for_owner(db, user.id)
    rows = (
        db.query(Collection)
        .filter(Collection.house_id == house.id)
        .order_by(Collection.request_date.desc())
        .limit(20)
        .all()
    )
    return [_enrich(c, user) for c in rows]


@router.get("/my/active", response_model=Optional[CollectionOut])
def my_active_collection(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _auto_miss_stale(db)
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")
    house = _get_house_for_owner(db, user.id)
    c = (
        db.query(Collection)
        .filter(
            Collection.house_id == house.id,
            Collection.status.in_([
                CollectionStatus.WAITING.value,
                CollectionStatus.ON_THE_WAY.value,
            ]),
        )
        .order_by(Collection.request_date.desc())
        .first()
    )
    return _enrich(c, user) if c else None


@router.post("/{collection_id}/confirm", response_model=CollectionOut)
def confirm_collection(
    collection_id: int,
    payload: ConfirmCollectionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = db.query(Collection).filter(Collection.id == collection_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Collection not found")
    if user.role != UserRole.HOUSE_OWNER.value or not c.house or c.house.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Not your collection")
    if c.status != CollectionStatus.COLLECTED.value:
        raise HTTPException(status_code=400, detail="Collection not yet collected")
    c.confirmed_by_owner = payload.confirmed
    c.owner_note = payload.note
    db.commit()
    db.refresh(c)
    return _enrich(c, user)


@router.get("/waiting", response_model=List[CollectionOut])
def waiting_collections(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    _auto_miss_stale(db)
    rows = (
        db.query(Collection)
        .filter(Collection.status == CollectionStatus.WAITING.value)
        .order_by(Collection.request_date.desc())
        .all()
    )
    enriched = [_enrich(c, user, lat, lng) for c in rows]
    enriched.sort(key=lambda x: (x.distance_km is None, x.distance_km or 0))
    return enriched


@router.get("/mine", response_model=List[CollectionOut])
def collector_collections(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    _auto_miss_stale(db)
    rows = (
        db.query(Collection)
        .filter(Collection.collector_id == user.id)
        .order_by(Collection.request_date.desc())
        .limit(20)
        .all()
    )
    return [_enrich(c, user) for c in rows]


@router.post("/{collection_id}/accept", response_model=CollectionOut)
def accept_collection(
    collection_id: int,
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    _auto_miss_stale(db)
    c = db.query(Collection).filter(Collection.id == collection_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Collection not found")
    if c.status != CollectionStatus.WAITING.value:
        raise HTTPException(status_code=400, detail=f"Collection is already {c.status}")

    c.status = CollectionStatus.ON_THE_WAY.value
    c.collector_id = user.id
    c.accepted_date = datetime.utcnow()
    db.commit()
    db.refresh(c)

    if c.house and c.house.owner:
        try:
            tricycle = (
                user.collector_profile.tricycle_number
                if user.collector_profile else "tricycle"
            )
            notify_on_the_way(
                c.house.owner.phone, c.house.owner.full_name,
                user.full_name, tricycle, db,
            )
        except Exception as e:
            print(f"[notify] on_the_way failed: {e}")

    return _enrich(c, user)


@router.post("/{collection_id}/collected", response_model=CollectionOut)
def mark_collected(
    collection_id: int,
    user: User = Depends(require_approved),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    c = db.query(Collection).filter(Collection.id == collection_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Collection not found")
    if c.collector_id != user.id:
        raise HTTPException(status_code=403, detail="Not assigned to you")
    if c.status != CollectionStatus.ON_THE_WAY.value:
        raise HTTPException(status_code=400, detail=f"Collection is {c.status}")

    c.status = CollectionStatus.COLLECTED.value
    c.collected_date = datetime.utcnow()
    db.commit()
    db.refresh(c)

    if c.house and c.house.owner:
        try:
            notify_collected(
                c.house.owner.phone, c.house.owner.full_name,
                user.full_name, db,
            )
        except Exception as e:
            print(f"[notify] collected failed: {e}")

    return _enrich(c, user)


@router.post("/location", response_model=MessageResponse)
def update_collector_location(
    payload: CollectorLocationIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    profile = db.query(Collector).filter(Collector.user_id == user.id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Collector profile missing")
    return MessageResponse(message=f"Location noted: {payload.lat},{payload.lng}")
