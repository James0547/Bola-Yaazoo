import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import Base, engine
from .routes import (
    account_routes,
    admin_routes,
    auth_routes,
    collections_routes,
    dump_routes,
    notifications_routes,
    payments_routes,
    reports_routes,
    schedules_routes,
    tracking_routes,
)
from .scheduler import start_scheduler
from .seed import seed_admin

settings = get_settings()
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_admin()
    start_scheduler()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

app.include_router(auth_routes.router)
app.include_router(admin_routes.router)
app.include_router(collections_routes.router)
app.include_router(dump_routes.router)
app.include_router(tracking_routes.router)
app.include_router(reports_routes.router)
app.include_router(payments_routes.router)
app.include_router(schedules_routes.router)
app.include_router(notifications_routes.router)
app.include_router(account_routes.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": "0.2.0"}


# ---------- Static frontend (MUST be last) ----------
frontend_dir = Path(__file__).resolve().parent.parent.parent / "frontend"   # ✅ 3 parents
print(f"[frontend] looking for: {frontend_dir}")
print(f"[frontend] exists: {frontend_dir.exists()}")
if frontend_dir.exists():
    index_file = frontend_dir / "index.html"
    print(f"[frontend] index.html exists: {index_file.exists()}")
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
else:
    print("[frontend] ❌ NOT FOUND — check folder location!")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)