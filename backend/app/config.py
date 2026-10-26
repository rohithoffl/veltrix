import os
from dataclasses import dataclass


def _normalise_db_url(url: str) -> str:
    """SQLAlchemy needs the explicit psycopg (v3) driver name in the URL."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    token_hours: int
    frontend_origins: list[str]
    gym_timezone: str
    razorpay_key_id: str
    razorpay_key_secret: str
    razorpay_webhook_secret: str

    # Membership
    membership_days: int = 30

    # Attendance / streak rules
    ping_cap_seconds: int = 120            # a single heartbeat can credit at most this much app time
    streak_min_app_seconds: int = 15 * 60  # must use the app inside the geofence for 15 minutes
    streak_min_workouts: int = 4           # ...and either log 4 workouts...
    streak_min_cardio_minutes: int = 30    # ...or 30 minutes of cardio/HIIT


def load_settings() -> Settings:
    return Settings(
        database_url=_normalise_db_url(os.environ["DATABASE_URL"]),
        secret_key=os.environ["SECRET_KEY"],
        token_hours=int(os.getenv("TOKEN_HOURS", "12")),
        frontend_origins=[
            o.strip() for o in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ],
        gym_timezone=os.getenv("GYM_TIMEZONE", "Asia/Kolkata"),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID", ""),
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET", ""),
        razorpay_webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET", ""),
    )


settings = load_settings()
