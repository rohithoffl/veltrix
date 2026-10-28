"""What each Veltrix tier includes, and the server-side check that enforces it."""
from fastapi import Depends, HTTPException
from sqlalchemy import text

from .common import today_for
from .db import get_db
from .security import User, current_user

FEATURES = {
    "free": {"basic_plans", "online_payments"},
    "pro": {
        "basic_plans", "online_payments",
        "ai_plans",        # personalised plans (Gemini or the full rules engine) with targets
        "meal_plans",      # Indian meal plans
        "plan_pdf",        # downloadable plan PDF
        "coaching",        # coach review/edit, weekly check-ins, chat, coach Today view
        "contest_prep",
        "analytics",       # all dashboard charts, drill-downs and CSV export
        "whatsapp",        # automatic WhatsApp welcome and renewal reminders
    },
}

PRO_ONLY_MESSAGE = "This is part of Veltrix Pro. Ask the gym owner, or contact the Veltrix team to upgrade."


def effective_tier(tier: str, pro_until, timezone: str) -> str:
    if tier == "pro" and (pro_until is None or pro_until >= today_for(timezone)):
        return "pro"
    return "free"


def tier_for(db, tenant_id: str) -> str:
    row = db.execute(text("select tier, pro_until, timezone from tenants where id = :t"), {"t": tenant_id}).mappings().first()
    return effective_tier(row["tier"], row["pro_until"], row["timezone"]) if row else "free"


def features_for(db, tenant_id: str) -> set[str]:
    return FEATURES[tier_for(db, tenant_id)]


def has_feature(db, tenant_id: str, feature: str) -> bool:
    return feature in features_for(db, tenant_id)


def require_feature(feature: str):
    """Route dependency: 402 if the caller's gym isn't on a tier that includes `feature`."""

    def checker(user: User = Depends(current_user), db=Depends(get_db)) -> User:
        if not has_feature(db, user.tenant_id, feature):
            raise HTTPException(402, PRO_ONLY_MESSAGE)
        return user

    return checker
