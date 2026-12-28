import threading
import time
from datetime import datetime

from .config import get_settings
from .database import SessionLocal
from .models import Collection, CollectionStatus, House, Schedule, User, UserRole
from .notifications import notify_missed, notify_schedule

settings = get_settings()

DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _auto_miss_stale() -> None:
    """Mark accepted-but-not-collected jobs as missed after N hours."""
    db = SessionLocal()
    try:
        from datetime import timedelta
        cutoff = datetime.utcnow() - timedelta(hours=settings.missed_after_hours)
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
        for c in stale:
            c.status = CollectionStatus.MISSED.value
            if c.collector:
                notify_missed(c.collector.phone, c.house.house_number if c.house else "?")
        if stale:
            db.commit()
            print(f"[scheduler] marked {len(stale)} stale collections as missed")
    finally:
        db.close()


def _create_scheduled_requests() -> None:
    """Create a `waiting` collection for every active schedule matching today."""
    db = SessionLocal()
    try:
        today_key = DAY_KEYS[datetime.utcnow().weekday()]   # mon..sun
        today_str = datetime.utcnow().strftime("%Y-%m-%d")

        schedules = (
            db.query(Schedule)
            .filter(Schedule.is_active.is_(True))
            .all()
        )
        created = 0
        for s in schedules:
            if s.last_run_date == today_str:
                continue
            days = [d.strip().lower() for d in (s.days or "").split(",") if d.strip()]
            if today_key not in days:
                continue

            house = db.query(House).filter(House.id == s.house_id).first()
            if not house:
                continue

            # skip if already an active request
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
                continue

            c = Collection(
                house_id=house.id,
                status=CollectionStatus.WAITING.value,
                request_lat=house.gps_lat,
                request_lng=house.gps_lng,
            )
            db.add(c)
            s.last_run_date = today_str
            if house.owner:
                notify_schedule(house.owner.phone, house.owner.full_name)
            created += 1

        if created:
            db.commit()
            print(f"[scheduler] auto-created {created} scheduled requests for {today_str}")
    finally:
        db.close()


def _tick() -> None:
    try:
        _auto_miss_stale()
        _create_scheduled_requests()
    except Exception as e:
        print(f"[scheduler] tick error: {e}")


def start_scheduler() -> None:
    """Start a daemon thread that runs _tick every N seconds."""
    if not settings.enable_scheduler:
        print("[scheduler] disabled by settings")
        return

    def loop():
        # small initial delay so the server finishes starting
        time.sleep(5)
        while True:
            _tick()
            time.sleep(settings.scheduler_interval_seconds)

    t = threading.Thread(target=loop, name="bola-scheduler", daemon=True)
    t.start()
    print(f"[scheduler] started · every {settings.scheduler_interval_seconds}s")