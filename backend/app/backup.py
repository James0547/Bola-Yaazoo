"""Daily SQLite backup. Run manually or via Windows Task Scheduler / cron.

Usage:
    python -m app.backup
"""
import shutil
from datetime import datetime
from pathlib import Path

from .config import get_settings
from .database import engine

settings = get_settings()


def backup_once() -> Path:
    backup_dir = Path(settings.backup_dir)
    backup_dir.mkdir(exist_ok=True)

    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    db_path = engine.url.database or "bola_yaazoo.db"
    src = Path(db_path)
    if not src.exists():
        raise FileNotFoundError(f"Database not found: {src}")

    dst = backup_dir / f"bola_yaazoo_{stamp}.db"
    shutil.copy2(src, dst)
    print(f"✅ Backup → {dst}")

    # prune old backups
    keep = settings.backup_keep_days
    all_backups = sorted(backup_dir.glob("bola_yaazoo_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in all_backups[keep:]:
        old.unlink()
        print(f"🗑️  Removed old backup: {old.name}")
    return dst


if __name__ == "__main__":
    backup_once()