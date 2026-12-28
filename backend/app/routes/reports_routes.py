from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin, save_upload
from ..database import get_db
from ..models import Collection, CollectionStatus, Report, ReportStatus, User, UserRole
from ..schemas import MessageResponse, ReportCreateIn, ReportOut, ReportResolveIn

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _enrich(r: Report) -> ReportOut:
    out = ReportOut.model_validate(r)
    if r.reporter:
        out.reporter_name = r.reporter.full_name
        out.reporter_role = r.reporter.role
    if r.reported:
        out.reported_name = r.reported.full_name
        out.reported_role = r.reported.role
    return out


@router.post("", response_model=ReportOut, status_code=201)
async def create_report(
    reported_id: int = Form(...),
    type: str = Form(...),
    reason: str = Form(...),
    collection_id: Optional[int] = Form(None),
    photo: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if reported_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot report yourself")
    reported = db.query(User).filter(User.id == reported_id).first()
    if not reported:
        raise HTTPException(status_code=404, detail="Reported user not found")

    # if collection_id given, ensure reporter is part of that collection
    if collection_id:
        c = db.query(Collection).filter(Collection.id == collection_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Collection not found")
        involved = {c.collector_id}
        if c.house:
            involved.add(c.house.owner_id)
        if user.id not in involved:
            raise HTTPException(status_code=403, detail="You are not part of this collection")

    r = Report(
        reporter_id=user.id,
        reported_id=reported_id,
        collection_id=collection_id,
        type=type.strip(),
        reason=reason.strip(),
        photo=save_upload(photo),
        status=ReportStatus.PENDING.value,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return _enrich(r)


@router.get("/my", response_model=List[ReportOut])
def my_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Report)
        .filter((Report.reporter_id == user.id) | (Report.reported_id == user.id))
        .order_by(Report.created_at.desc())
        .all()
    )
    return [_enrich(r) for r in rows]


@router.get("/admin", response_model=List[ReportOut])
def all_reports(
    status: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Report)
    if status:
        q = q.filter(Report.status == status)
    rows = q.order_by(Report.created_at.desc()).all()
    return [_enrich(r) for r in rows]


@router.post("/{report_id}/resolve", response_model=ReportOut)
def resolve_report(
    report_id: int,
    payload: ReportResolveIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    r = db.query(Report).filter(Report.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found")
    if payload.status not in ("resolved", "dismissed"):
        raise HTTPException(status_code=400, detail="status must be resolved or dismissed")
    r.status = payload.status
    r.admin_note = payload.admin_note
    r.resolved_at = datetime.utcnow()
    db.commit()
    db.refresh(r)
    return _enrich(r)


@router.get("/alerts/missed", response_model=List[dict])
def missed_alerts(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Accepted collections not collected within 2 hours → RED alert."""
    cutoff = datetime.utcnow() - timedelta(hours=2)
    rows = (
        db.query(Collection)
        .filter(
            Collection.status == CollectionStatus.ON_THE_WAY.value,
            Collection.accepted_date.isnot(None),
            Collection.accepted_date < cutoff,
            Collection.collected_date.is_(None),
        )
        .all()
    )
    out = []
    for c in rows:
        out.append({
            "collection_id": c.id,
            "house_number": c.house.house_number if c.house else None,
            "owner_name": c.house.owner.full_name if c.house and c.house.owner else None,
            "collector_id": c.collector_id,
            "collector_name": c.collector.full_name if c.collector else None,
            "accepted_date": c.accepted_date.isoformat() if c.accepted_date else None,
            "hours_overdue": round((datetime.utcnow() - c.accepted_date).total_seconds() / 3600, 1)
            if c.accepted_date else None,
        })
    return out