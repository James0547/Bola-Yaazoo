from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_admin
from ..database import get_db
from ..models import NotificationLog, Payment, User
from ..notifications import send_sms
from ..schemas import MessageResponse, NotificationLogOut, ReceiptOut

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/admin/logs", response_model=List[NotificationLogOut])
def logs(limit: int = 100, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return (
        db.query(NotificationLog)
        .order_by(NotificationLog.created_at.desc())
        .limit(min(limit, 500))
        .all()
    )


@router.post("/admin/test", response_model=MessageResponse)
def test_send(
    phone: str,
    message: str = "Bola Yaazoo test message ✅",
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    log = send_sms(phone, message, db)
    return MessageResponse(message=f"Status: {log.status} (provider: {log.provider})")


# ---------- Receipt ----------
@router.get("/receipt/{payment_id}", response_model=ReceiptOut)
def receipt(payment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = db.query(Payment).filter(Payment.id == payment_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Payment not found")
    house = p.house
    # only owner or admin can fetch the receipt
    if user.role != "admin" and (not house or house.owner_id != user.id):
        raise HTTPException(status_code=403, detail="Not allowed")

    out = ReceiptOut(
        payment_id=p.id,
        date=p.paid_at,
        house_number=house.house_number if house else "-",
        house_location=house.location if house else "-",
        house_region=house.region if house else "-",
        owner_name=house.owner.full_name if house and house.owner else "-",
        owner_phone=house.owner.phone if house and house.owner else "-",
        amount=p.amount,
        method=p.method,
        reference=p.reference,
        collector_name=p.collection.collector.full_name if p.collection and p.collection.collector else None,
        tricycle_number=(p.collection.collector.collector_profile.tricycle_number
                         if p.collection and p.collection.collector and p.collection.collector.collector_profile else None),
        collection_date=p.collection.collected_date if p.collection else None,
    )
    return out