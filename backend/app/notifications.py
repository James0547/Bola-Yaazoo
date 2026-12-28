from typing import Optional

from sqlalchemy.orm import Session

from .config import get_settings
from .models import NotificationLog

settings = get_settings()


def _send_console(phone: str, message: str) -> tuple[str, Optional[str]]:
    print(f"\n📩 [Bola Yaazoo → {phone}]\n   {message}\n")
    return "simulated", None


def _send_twilio(phone: str, message: str) -> tuple[str, Optional[str]]:
    try:
        from twilio.rest import Client  # optional dependency
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        to = phone if phone.startswith("+") else "+233" + phone[1:]
        client.messages.create(body=message, from_=settings.twilio_from, to=to)
        return "sent", None
    except Exception as e:
        return "failed", str(e)


def send_sms(to_phone: str, message: str, db: Optional[Session] = None,
             channel: str = "sms") -> NotificationLog:
    """Send an SMS via the configured provider and log it."""
    provider = settings.notify_provider.lower()
    if provider == "twilio":
        status, err = _send_twilio(to_phone, message)
    else:
        status, err = _send_console(to_phone, message)

    log = NotificationLog(
        channel=channel,
        to_phone=to_phone,
        message=message,
        provider=provider,
        status=status,
        error=err,
    )
    if db:
        db.add(log)
        db.commit()
        db.refresh(log)
    return log


# ---------- Templates ----------
def notify_on_the_way(owner_phone: str, owner_name: str,
                      collector_name: str, tricycle: str, db: Optional[Session] = None):
    msg = (f"Bola Yaazoo 🛺 Hello {owner_name}, your collector {collector_name} "
           f"({tricycle or 'tricycle'}) is on the way. Please keep your bola ready. "
           f"Clean House, Clean Community.")
    return send_sms(owner_phone, msg, db)


def notify_collected(owner_phone: str, owner_name: str,
                     collector_name: str, db: Optional[Session] = None):
    msg = (f"Bola Yaazoo ✅ Hello {owner_name}, {collector_name} has collected your bola. "
           f"Please confirm in the app. Thanks!")
    return send_sms(owner_phone, msg, db)


def notify_new_request(collector_phone: str, house_number: str, location: str,
                       db: Optional[Session] = None):
    msg = (f"Bola Yaazoo 📍 New bola request: House {house_number}, {location}. "
           f"Open the app to accept.")
    return send_sms(collector_phone, msg, db)


def notify_missed(collector_phone: str, house_number: str, db: Optional[Session] = None):
    msg = (f"Bola Yaazoo ⚠️ You accepted a collection at House {house_number} "
           f"over 2 hours ago but haven't marked it collected. Please act now or admin "
           f"will be alerted.")
    return send_sms(collector_phone, msg, db)


def notify_schedule(owner_phone: str, owner_name: str, db: Optional[Session] = None):
    msg = (f"Bola Yaazoo 🔁 Hello {owner_name}, a collection request was auto-created "
           f"for you today as per your schedule. A collector will accept shortly.")
    return send_sms(owner_phone, msg, db)