import os
import re
import uuid
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, UploadFile, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .config import GHANA_REGIONS, get_settings
from .database import get_db
from .models import User, UserRole

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


# ---------- Passwords / JWT ----------
def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user: User) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": str(user.id), "role": user.role, "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


# ---------- Dependencies ----------
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError, TypeError):
        raise credentials_exc

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_exc
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account suspended. Contact admin.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def require_approved(user: User = Depends(get_current_user)) -> User:
    if not user.is_approved and user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=403, detail="Account pending admin approval")
    return user


# ---------- Validation helpers ----------
_PHONE_RE = re.compile(r"^(\+233\d{9}|0\d{9})$")


def normalize_phone(phone: str) -> str:
    phone = phone.strip().replace(" ", "")
    if not _PHONE_RE.match(phone):
        raise HTTPException(
            status_code=400,
            detail="Invalid phone. Use 0XXXXXXXXX (10 digits) or +233XXXXXXXXX",
        )
    if phone.startswith("+233"):
        return "0" + phone[4:]
    return phone


def validate_region(region: str) -> str:
    if region not in GHANA_REGIONS:
        raise HTTPException(status_code=400, detail=f"Invalid region: {region}")
    return region


def save_upload(file: Optional[UploadFile]) -> Optional[str]:
    if not file or not file.filename:
        return None
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid file type: {ext}")
    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)
    with open(path, "wb") as f:
        f.write(file.file.read())
    return f"/uploads/{filename}"