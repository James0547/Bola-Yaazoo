from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import (
    create_access_token,
    get_current_user,
    hash_password,
    normalize_phone,
    save_upload,
    validate_region,
    verify_password,
)
from ..database import get_db
from ..models import Collector, House, User, UserRole
from ..schemas import LoginRequest, LoginResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register/collector", response_model=UserOut, status_code=201)
async def register_collector(
    full_name: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
    ghana_card: str = Form(...),
    tricycle_number: str = Form(...),
    tricycle_colour: str = Form(...),
    region: str = Form(...),
    location: str = Form(...),
    tricycle_plate: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    tricycle_photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    phone_n = normalize_phone(phone)
    if db.query(User).filter(User.phone == phone_n).first():
        raise HTTPException(status_code=400, detail="Phone number already registered")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    validate_region(region)

    user = User(
        full_name=full_name.strip(),
        phone=phone_n,
        password_hash=hash_password(password),
        role=UserRole.COLLECTOR.value,
        photo=save_upload(photo),
        region=region,
        location=location.strip(),
        is_approved=False,
    )
    db.add(user)
    db.flush()

    db.add(
        Collector(
            user_id=user.id,
            ghana_card=ghana_card.strip(),
            tricycle_number=tricycle_number.strip(),
            tricycle_colour=tricycle_colour.strip(),
            tricycle_plate=tricycle_plate.strip() if tricycle_plate else None,
            tricycle_photo=save_upload(tricycle_photo),
            is_approved=False,
        )
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/register/house-owner", response_model=UserOut, status_code=201)
async def register_house_owner(
    full_name: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
    house_number: str = Form(...),
    region: str = Form(...),
    location: str = Form(...),
    landmark: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    phone_n = normalize_phone(phone)
    if db.query(User).filter(User.phone == phone_n).first():
        raise HTTPException(status_code=400, detail="Phone number already registered")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    validate_region(region)

    user = User(
        full_name=full_name.strip(),
        phone=phone_n,
        password_hash=hash_password(password),
        role=UserRole.HOUSE_OWNER.value,
        photo=save_upload(photo),
        region=region,
        location=location.strip(),
        is_approved=False,
    )
    db.add(user)
    db.flush()

    db.add(
        House(
            owner_id=user.id,
            house_number=house_number.strip(),
            region=region,
            location=location.strip(),
            landmark=landmark.strip() if landmark else None,
        )
    )
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    phone_n = normalize_phone(payload.phone)
    user = db.query(User).filter(User.phone == phone_n).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid phone or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account suspended. Contact admin.")
    if not user.is_approved and user.role != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=403,
            detail="Your account is awaiting admin approval. Please try again later.",
        )
    token = create_access_token(user)
    return LoginResponse(access_token=token, user=user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user

@router.get("/lookup")
def lookup_user(phone: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    phone_n = normalize_phone(phone)
    u = db.query(User).filter(User.phone == phone_n).first()
    if not u:
        raise HTTPException(404, "User not found")
    return {"id": u.id, "full_name": u.full_name, "role": u.role}