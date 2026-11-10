"""All configuration comes from environment variables, validated once at startup."""
import os
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    pass


def _normalise_db_url(url: str) -> str:
    """SQLAlchemy needs the explicit psycopg (v3) driver name in the URL."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _wa_from(raw: str) -> str:
    """Accepts '+14155238886', '14155238886' or 'whatsapp:+14155238886'."""
    v = raw.strip().replace(" ", "")
    if not v:
        return ""
    if v.startswith("whatsapp:"):
        v = v[len("whatsapp:"):]
    return "whatsapp:+" + v.lstrip("+")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    secret_key: str
    data_secret: str
    frontend_origins: list[str]
    staff_token_hours: int
    member_token_days: int
    razorpay_key_id: str
    razorpay_key_secret: str
    razorpay_webhook_secret: str
    plan_engine: str
    gemini_api_key: str
    gemini_model: str
    gemini_timeout_seconds: int
    log_json: bool
    public_app_url: str
    whatsapp_phone_number_id: str
    whatsapp_token: str
    whatsapp_api_version: str
    wa_template_welcome: str
    wa_template_renewal: str
    wa_template_lang: str
    jobs_secret: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_whatsapp_from: str
    twilio_content_sid_welcome: str
    twilio_content_sid_renewal: str
    twilio_sandbox_join: str

    # Attendance and streak rules
    ping_cap_seconds: int = 120
    streak_min_app_seconds: int = 15 * 60
    streak_min_workouts: int = 4
    streak_min_workout_minutes: int = 5
    streak_min_cardio_minutes: int = 30

    # Login throttling
    login_max_failures: int = 5
    login_ip_max_failures: int = 30
    login_window_minutes: int = 15

    # Workout and diet plans run for 30 days and are then due for a change.
    plan_refresh_days: int = 30

    # Platform console and monitoring
    platform_token_hours: int = 4
    impersonation_minutes: int = 30
    usage_flush_seconds: int = 60  # 0 turns the background flush off (tests flush by hand)
    slow_request_ms: int = 1500
    invoice_link_days: int = 90
    public_api_url: str = ""  # e.g. https://veltrix-api.onrender.com; falls back to the request's own host
    extra: dict = field(default_factory=dict)

    @property
    def signing_key(self) -> str:
        """The key that signs tokens and share links."""
        return self.secret_key

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def payments_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)


def load_settings() -> Settings:
    env = os.getenv("APP_ENV", "development").strip().lower()
    db = os.getenv("DATABASE_URL")
    if not db:
        raise ConfigError("DATABASE_URL is not set")

    secret = os.getenv("SECRET_KEY", "")
    data_secret = os.getenv("DATA_SECRET", "")
    if env == "production":
        if len(secret) < 32:
            raise ConfigError("SECRET_KEY must be at least 32 characters in production")
        if len(data_secret) < 32:
            raise ConfigError("DATA_SECRET must be at least 32 characters in production")
    else:
        secret = secret or "dev-only-secret-key-change-me-0123456789"
        data_secret = data_secret or "dev-only-data-secret-change-me-0123456789"

    origins = [o.strip().rstrip("/") for o in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

    return Settings(
        env=env,
        database_url=_normalise_db_url(db),
        secret_key=secret,
        data_secret=data_secret,
        frontend_origins=origins,
        staff_token_hours=int(os.getenv("STAFF_TOKEN_HOURS", "12")),
        member_token_days=int(os.getenv("MEMBER_TOKEN_DAYS", "30")),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID", ""),
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET", ""),
        razorpay_webhook_secret=os.getenv("RAZORPAY_WEBHOOK_SECRET", ""),
        plan_engine=os.getenv("PLAN_ENGINE", "rules").strip().lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite,gemini-3.1-flash-lite").strip(),
        gemini_timeout_seconds=int(os.getenv("GEMINI_TIMEOUT_SECONDS", "40")),
        log_json=_bool("LOG_JSON", env == "production"),
        public_app_url=os.getenv("PUBLIC_APP_URL", origins[0] if origins else "").rstrip("/"),
        whatsapp_phone_number_id=os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip(),
        whatsapp_token=os.getenv("WHATSAPP_TOKEN", "").strip(),
        whatsapp_api_version=os.getenv("WHATSAPP_API_VERSION", "v23.0").strip(),
        wa_template_welcome=os.getenv("WA_TEMPLATE_WELCOME", "veltrix_welcome").strip(),
        wa_template_renewal=os.getenv("WA_TEMPLATE_RENEWAL", "veltrix_renewal").strip(),
        wa_template_lang=os.getenv("WA_TEMPLATE_LANG", "en").strip(),
        jobs_secret=os.getenv("JOBS_SECRET", "").strip(),
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        twilio_whatsapp_from=_wa_from(os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")),
        twilio_content_sid_welcome=os.getenv("TWILIO_CONTENT_SID_WELCOME", "").strip(),
        twilio_content_sid_renewal=os.getenv("TWILIO_CONTENT_SID_RENEWAL", "").strip(),
        twilio_sandbox_join=os.getenv("TWILIO_SANDBOX_JOIN", "").strip(),
        platform_token_hours=int(os.getenv("PLATFORM_TOKEN_HOURS", "4")),
        usage_flush_seconds=int(os.getenv("USAGE_FLUSH_SECONDS", "60")),
        slow_request_ms=int(os.getenv("SLOW_REQUEST_MS", "1500")),
        public_api_url=os.getenv("PUBLIC_API_URL", "").strip().rstrip("/"),
    )


settings = load_settings()
