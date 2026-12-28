from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Bola Yaazoo"
    secret_key: str = "change-me-in-production-use-a-long-random-string"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7
    database_url: str = "sqlite:///./bola_yaazoo.db"

    # --- Notifications ---
    notify_provider: str = "console"   # console | twilio | hubtel | mnotify
    notify_sms_from: str = "BolaYaazoo"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from: str = ""

    # --- Scheduler ---
    enable_scheduler: bool = True
    scheduler_interval_seconds: int = 300          # check every 5 min
    missed_after_hours: int = 2
    auto_missed_after_minutes: int = 120

    # --- Backup ---
    backup_dir: str = "backups"
    backup_keep_days: int = 30

    class Config:
        env_file = ".env"


@lru_cache
def get_settings() -> Settings:
    return Settings()


GHANA_REGIONS = [
    "Greater Accra", "Ashanti", "Western", "Western North", "Central",
    "Eastern", "Volta", "Oti", "Northern", "Savannah", "North East",
    "Upper East", "Upper West", "Bono", "Bono East", "Ahafo",
]