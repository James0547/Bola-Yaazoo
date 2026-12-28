from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin
from ..database import get_db
from ..models import (
    Collection,
    DeleteRequest,
    DeleteRequestStatus,
    DumpLog,
    House,
    Payment,
    Rating,
    Report,
    Schedule,
    Tracking,
    Trip,
    TripStop,
    User,
    UserRole,
)
from ..schemas import DeleteRequestIn, DeleteRequestOut, DeleteResolveIn, MessageResponse

router = APIRouter(prefix="/api/account", tags=["account"])


def _enrich(r: DeleteRequest) -> DeleteRequestOut:
    out = DeleteRequestOut.model_validate(r)
    if r.user:
        out.user_name = r.user.full_name
        out.user_phone = r.user.phone
        out.user_role = r.user.role
    return out


# ---------- USER SIDE ----------
@router.post("/delete-request", response_model=DeleteRequestOut, status_code=201)
def request_delete(
    payload: DeleteRequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == UserRole.ADMIN.value:
        raise HTTPException(400, "Admin account cannot be deleted")

    existing = db.query(DeleteRequest).filter(DeleteRequest.user_id == user.id).first()
    if existing:
        if existing.status == DeleteRequestStatus.PENDING.value:
            raise HTTPException(400, "You already have a pending delete request")
        existing.reason = payload.reason
        existing.status = DeleteRequestStatus.PENDING.value
        existing.admin_note = None
        existing.resolved_at = None
        db.commit()
        db.refresh(existing)
        return _enrich(existing)

    req = DeleteRequest(user_id=user.id, reason=payload.reason)
    db.add(req)
    db.commit()
    db.refresh(req)
    return _enrich(req)


@router.get("/delete-request/my", response_model=Optional[DeleteRequestOut])
def my_delete_request(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.query(DeleteRequest).filter(DeleteRequest.user_id == user.id).first()
    return _enrich(req) if req else None


# ---------- ADMIN SIDE ----------
@router.get("/delete-requests", response_model=List[DeleteRequestOut])
def list_delete_requests(
    status: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(DeleteRequest)
    if status:
        q = q.filter(DeleteRequest.status == status)
    rows = q.order_by(DeleteRequest.created_at.desc()).all()
    return [_enrich(r) for r in rows]


def _hard_delete_user(db: Session, user: User) -> None:
    """Remove a user and everything tied to them."""
    houses = db.query(House).filter(House.owner_id == user.id).all()
    for h in houses:
        db.query(Collection).filter(Collection.house_id == h.id).delete()
        db.query(Payment).filter(Payment.house_id == h.id).delete()
        db.query(Schedule).filter(Schedule.house_id == h.id).delete()
        db.delete(h)

    trips = db.query(Trip).filter(Trip.collector_id == user.id).all()
    for t in trips:
        db.query(TripStop).filter(TripStop.trip_id == t.id).delete()
        db.query(DumpLog).filter(DumpLog.trip_id == t.id).delete()
        db.delete(t)

    db.query(Tracking).filter(Tracking.collector_id == user.id).delete()
    db.query(Collection).filter(Collection.collector_id == user.id).delete()
    db.query(Rating).filter(Rating.collector_id == user.id).delete()
    db.query(DeleteRequest).filter(DeleteRequest.user_id == user.id).delete()
    db.query(Report).filter(
        (Report.reporter_id == user.id) | (Report.reported_id == user.id)
    ).delete()

    db.delete(user)


@router.post("/delete-requests/{request_id}/resolve", response_model=MessageResponse)
def resolve_delete_request(
    request_id: int,
    payload: DeleteResolveIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    req = db.query(DeleteRequest).filter(DeleteRequest.id == request_id).first()
    if not req:
        raise HTTPException(404, "Delete request not found")
    if req.status != DeleteRequestStatus.PENDING.value:
        raise HTTPException(400, f"Already {req.status}")

    if payload.approve:
        user = db.query(User).filter(User.id == req.user_id).first()
        if not user:
            raise HTTPException(404, "User not found")
        _hard_delete_user(db, user)
        db.commit()
        return MessageResponse(message="User deleted permanently")

    req.status = DeleteRequestStatus.REJECTED.value
    req.admin_note = payload.admin_note
    req.resolved_at = datetime.utcnow()
    db.commit()
    return MessageResponse(message="Delete request rejected")