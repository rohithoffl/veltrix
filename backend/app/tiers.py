"""
What each gym can use, and the server-side check that enforces it.

Two layers decide it:
  1. The tier (Free / Pro) gives a default set of features.
  2. The Veltrix team can switch any single module on or off for one gym (`tenants.modules`). An explicit
     switch always wins over the tier. Gym staff cannot change either layer.
"""
from fastapi import Depends, HTTPException
from sqlalchemy import text

from .common import today_for
from .db import get_db
from .security import User, current_user

# Features that are on for every gym unless the Veltrix team switches them off.
CORE_MODULES = {
    "online_payments", "basic_plans",
    "store",        # fridge / shop: stock, desk sales, member requests
    "promotions",   # package offers (extra months, % or rupees off)
    "activities",   # extra packages such as Zumba, swimming, kickboxing, MMA
    "pt",           # personal training add-on packages and session tracking
    "rewards",      # streak rewards, badges
    "play",         # levels, personal records, challenges, leaderboard
    "shifts",       # trainer clock-in / clock-out
}

PRO_MODULES = {
    "ai_plans",        # personalised plans (Gemini or the full rules engine) with targets
    "meal_plans",      # Indian meal plans
    "plan_pdf",        # downloadable plan PDF
    "coaching",        # coach review/edit, weekly check-ins, chat, coach Today view
    "contest_prep",
    "analytics",       # all dashboard charts, drill-downs and CSV export
    "whatsapp",        # automatic WhatsApp welcome and renewal reminders
}

FEATURES = {
    "free": set(CORE_MODULES),
    "pro": set(CORE_MODULES) | PRO_MODULES,
}

# What the platform console shows when switching modules for a gym.
MODULE_CATALOG = [
    {"key": "store", "label": "Store / fridge (drinks and snacks)", "group": "Shop and promotions"},
    {"key": "supplements", "label": "Supplements shelf", "group": "Shop and promotions"},
    {"key": "cafe", "label": "Cafe (food and drinks made to order)", "group": "Shop and promotions"},
    {"key": "marketplace", "label": "Marketplace (merchandise and partner products)", "group": "Shop and promotions"},
    {"key": "promotions", "label": "Promotions and offers on packages", "group": "Shop and promotions"},
    {"key": "activities", "label": "Extra activities (Zumba, swimming, MMA...)", "group": "Gym floor"},
    {"key": "pt", "label": "Personal training add-on", "group": "Gym floor"},
    {"key": "shifts", "label": "Trainer shifts", "group": "Gym floor"},
    {"key": "facilities", "label": "Facilities (steam, sauna...) included in packages", "group": "Gym floor"},
    {"key": "leads", "label": "Leads and enquiry form (track people who enquire before joining)", "group": "Gym floor"},
    {"key": "rewards", "label": "Streak rewards and badges", "group": "Members"},
    {"key": "play", "label": "Levels, records and challenges", "group": "Members"},
    {"key": "online_payments", "label": "Online payments", "group": "Money"},
    {"key": "ai_plans", "label": "Personalised workout plans", "group": "Coaching"},
    {"key": "meal_plans", "label": "Diet plans", "group": "Coaching"},
    {"key": "plan_pdf", "label": "Plan PDF download", "group": "Coaching"},
    {"key": "coaching", "label": "Coach review, check-ins and chat", "group": "Coaching"},
    {"key": "contest_prep", "label": "Contest prep", "group": "Coaching"},
    {"key": "analytics", "label": "Dashboard charts and exports", "group": "Insight"},
    {"key": "whatsapp", "label": "Automatic WhatsApp messages", "group": "Insight"},
]
# Each shop section is its own module. Only "store" is on by default; the Veltrix team switches the others on per gym.
SHOP_SECTIONS = ("store", "supplements", "cafe", "marketplace")
SHOP_SECTION_LABELS = {"store": "Fridge", "supplements": "Supplements", "cafe": "Cafe", "marketplace": "Marketplace"}

ALL_MODULES = {m["key"] for m in MODULE_CATALOG} | CORE_MODULES | PRO_MODULES

PRO_ONLY_MESSAGE = "This is part of Veltrix Pro. Ask the gym owner, or contact the Veltrix team to upgrade."
OFF_MESSAGE = "This isn't switched on for your gym. Ask the gym owner."


def effective_tier(tier: str, pro_until, timezone: str) -> str:
    if tier == "pro" and (pro_until is None or pro_until >= today_for(timezone)):
        return "pro"
    return "free"


def clean_modules(raw) -> dict[str, bool]:
    """Only known module names with true/false values survive."""
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if k in ALL_MODULES and isinstance(v, bool)}


def resolve(tier: str, overrides: dict | None) -> set[str]:
    on = set(FEATURES[tier])
    for key, value in clean_modules(overrides or {}).items():
        (on.add if value else on.discard)(key)
    return on


def _tenant_row(db, tenant_id: str):
    return db.execute(
        text("select tier, pro_until, timezone, modules, lifecycle from tenants where id = :t"), {"t": tenant_id}
    ).mappings().first()


def tier_for(db, tenant_id: str) -> str:
    row = _tenant_row(db, tenant_id)
    return effective_tier(row["tier"], row["pro_until"], row["timezone"]) if row else "free"


def features_for(db, tenant_id: str) -> set[str]:
    row = _tenant_row(db, tenant_id)
    if row is None:
        return set()
    return resolve(effective_tier(row["tier"], row["pro_until"], row["timezone"]), row["modules"])


def has_feature(db, tenant_id: str, feature: str) -> bool:
    return feature in features_for(db, tenant_id)


def require_feature(feature: str):
    """Route dependency: 402 if the tier lacks `feature`, 403 if the Veltrix team switched it off for this gym."""

    def checker(user: User = Depends(current_user), db=Depends(get_db)) -> User:
        row = _tenant_row(db, user.tenant_id)
        tier = effective_tier(row["tier"], row["pro_until"], row["timezone"])
        if feature in resolve(tier, row["modules"]):
            return user
        explicitly_off = clean_modules(row["modules"]).get(feature) is False
        if feature in PRO_MODULES and not explicitly_off:
            raise HTTPException(402, PRO_ONLY_MESSAGE)
        raise HTTPException(403, OFF_MESSAGE)

    return checker


def shop_sections_for(db, tenant_id: str) -> list[str]:
    """The shop sections switched on for this gym, in display order."""
    on = features_for(db, tenant_id)
    return [k for k in SHOP_SECTIONS if k in on]


def require_any_shop():
    """For routes that serve the whole shop (store, supplements, cafe, marketplace): at least one section must be on."""
    def dep(user: User = Depends(current_user), db=Depends(get_db)) -> User:
        if not shop_sections_for(db, user.tenant_id):
            raise HTTPException(403, OFF_MESSAGE)
        return user
    return dep
