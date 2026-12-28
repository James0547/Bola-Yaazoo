from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin
from ..database import get_db
from ..models import Collection, CollectionStatus, House, Collector, Tracking, User, UserRole
from ..schemas import (
    CollectionOut,
    MessageResponse,
    TrackingOut,
    TrackingPingIn,
)

router = APIRouter(prefix="/api/tracking", tags=["tracking"])

STALE_AFTER_MINUTES = 2  # ignore pings older than this


def _latest_pings(db: Session) -> List[Tracking]:
    """Return the most recent ping per collector (last 2 minutes)."""
    cutoff = datetime.utcnow() - timedelta(minutes=STALE_AFTER_MINUTES)
    rows = (
        db.query(Tracking)
        .filter(Tracking.updated_at >= cutoff)
        .order_by(Tracking.collector_id, Tracking.updated_at.desc())
        .all()
    )
    seen = {}
    for r in rows:
        if r.collector_id not in seen:
            seen[r.collector_id] = r
    return list(seen.values())


def _busy_collector_ids(db: Session) -> set:
    rows = (
        db.query(Collection.collector_id)
        .filter(Collection.status == CollectionStatus.ON_THE_WAY.value)
        .all()
    )
    return {r[0] for r in rows if r[0]}


# ---------- Collector pushes GPS ----------
@router.post("/ping", response_model=MessageResponse)
def ping(
    payload: TrackingPingIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != UserRole.COLLECTOR.value:
        raise HTTPException(status_code=403, detail="Collector only")
    db.add(Tracking(collector_id=user.id, lat=payload.lat, lng=payload.lng))
    # keep last 200 pings per collector to avoid unbounded growth
    old = (
        db.query(Tracking)
        .filter(Tracking.collector_id == user.id)
        .order_by(Tracking.updated_at.desc())
        .offset(200)
        .all()
    )
    for o in old:
        db.delete(o)
    db.commit()
    return MessageResponse(message="Location updated")


# ---------- Any authenticated user sees their own relevant collector ----------
@router.get("/my-collector", response_model=Optional[TrackingOut])
def my_collector(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """House owner: who is coming to my house right now (on_the_way)? """
    if user.role != UserRole.HOUSE_OWNER.value:
        raise HTTPException(status_code=403, detail="House owner only")

    house = db.query(House).filter(House.owner_id == user.id).first()
    if not house:
        return None

    active = (
        db.query(Collection)
        .filter(
            Collection.house_id == house.id,
            Collection.status == CollectionStatus.ON_THE_WAY.value,
            Collection.collector_id.isnot(None),
        )
        .order_by(Collection.accepted_date.desc())
        .first()
    )
    if not active or not active.collector_id:
        return None

    ping = (
        db.query(Tracking)
        .filter(Tracking.collector_id == active.collector_id)
        .order_by(Tracking.updated_at.desc())
        .first()
    )
    if not ping:
        return None

    collector_user = db.query(User).filter(User.id == active.collector_id).first()
    cp = db.query(Collector).filter(Collector.user_id == active.collector_id).first()
    out = TrackingOut.model_validate(ping)
    if collector_user:
        out.collector_name = collector_user.full_name
        out.collector_phone = collector_user.phone
    if cp:
        out.tricycle_number = cp.tricycle_number
        out.tricycle_colour = cp.tricycle_colour
    out.is_busy = True
    return out


# ---------- Admin sees ALL collectors ----------
@router.get("/all", response_model=List[TrackingOut])
def all_collectors(
    admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    pings = _latest_pings(db)
    busy = _busy_collector_ids(db)
    result = []
    for p in pings:
        u = db.query(User).filter(User.id == p.collector_id).first()
        cp = db.query(Collector).filter(Collector.user_id == p.collector_id).first()
        out = TrackingOut.model_validate(p)
        if u:
            out.collector_name = u.full_name
            out.collector_phone = u.phone
        if cp:
            out.tricycle_number = cp.tricycle_number
            out.tricycle_colour = cp.tricycle_colour
        out.is_busy = p.collector_id in busy
        result.append(out)
    return result


@router.get("/collector/{collector_id}", response_model=Optional[TrackingOut])
def collector_position(
    collector_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ping = (
        db.query(Tracking)
        .filter(Tracking.collector_id == collector_id)
        .order_by(Tracking.updated_at.desc())
        .first()
    )
    if not ping:
        return None
    u = db.query(User).filter(User.id == collector_id).first()
    cp = db.query(Collector).filter(Collector.user_id == collector_id).first()
    out = TrackingOut.model_validate(ping)
    if u:
        out.collector_name = u.full_name
        out.collector_phone = u.phone
    if cp:
        out.tricycle_number = cp.tricycle_number
        out.tricycle_colour = cp.tricycle_colour
    return out