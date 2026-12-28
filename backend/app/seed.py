from .auth import hash_password
from .database import SessionLocal
from .models import User, UserRole


def seed_admin() -> None:
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.role == UserRole.ADMIN.value).first()
        if admin:
            return
        admin = User(
            full_name="System Admin",
            phone="0240000000",
            password_hash=hash_password("admin123"),
            role=UserRole.ADMIN.value,
            is_approved=True,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        print("✅ Admin seeded → phone: 0240000000 · password: admin123")
    finally:
        db.close()