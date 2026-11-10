"""
Packages and offers.

A plan's own bonus (e.g. "12 months + 2 months free") always applies. On top of that, at most one
offer can be used per payment: extra months, extra days, a percentage off or a flat amount off.
"""
import calendar
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import text

OFFER_KINDS = {"bonus_months", "bonus_days", "percent_off", "flat_off"}


def add_months(d: date, months: int) -> date:
    """Calendar months, clamping the day: 31 Jan + 1 month = 28/29 Feb."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def plan_length(plan: dict) -> str:
    return plural(plan["duration_months"], "month") if plan.get("duration_months") else plural(plan["duration_days"], "day")


def bonus_text(months: int, days: int) -> str:
    parts = [plural(months, "month")] if months else []
    if days:
        parts.append(plural(days, "day"))
    return " and ".join(parts) + " free" if parts else ""


def offer_text(o: dict) -> str:
    v = o["value"]
    return {
        "bonus_months": f"{plural(v, 'month')} free",
        "bonus_days": f"{plural(v, 'day')} free",
        "percent_off": f"{v}% off",
        "flat_off": f"₹{v:,} off",
    }[o["kind"]]


def period_end(start: date, plan: dict, bonus_months: int = 0, bonus_days: int = 0) -> date:
    if plan.get("duration_months"):
        end = add_months(start, plan["duration_months"] + bonus_months)
    else:
        end = add_months(start + timedelta(days=plan["duration_days"]), bonus_months)
    return end + timedelta(days=bonus_days) - timedelta(days=1)


def _applies(o: dict, plan: dict, today: date) -> bool:
    if not o["active"]:
        return False
    if o["valid_from"] and today < o["valid_from"]:
        return False
    if o["valid_until"] and today > o["valid_until"]:
        return False
    if o["plan_ids"]:
        return str(plan["id"]) in {str(x) for x in o["plan_ids"]}
    return plan["kind"] == "membership"


def active_offers(db, tenant_id: str) -> list[dict]:
    from ..tiers import has_feature  # local import: tiers needs the database layer, which needs this package

    if not has_feature(db, tenant_id, "promotions"):  # the Veltrix team switched promotions off for this gym
        return []
    rows = db.execute(
        text("select * from offers where tenant_id = :t and active order by created_at"), {"t": tenant_id}
    ).mappings().all()
    return [dict(o) for o in rows]


def offers_for(db, tenant_id: str, plan: dict, today: date, offers: list[dict] | None = None) -> list[dict]:
    """Offers that apply to this plan today. Pass `offers` (from active_offers) when quoting many plans, to read them once."""
    pool = offers if offers is not None else active_offers(db, tenant_id)
    return [o for o in pool if _applies(o, plan, today)]


def quote(db, tenant_id: str, plan: dict, offer_id: str | None, today: date, offers: list[dict] | None = None) -> dict:
    """What this plan costs and how long it lasts today, with an optional offer. Raises if the offer doesn't apply."""
    price = plan["price_inr"]
    bonus_m, bonus_d = plan.get("bonus_months") or 0, plan.get("bonus_days") or 0
    offer = None
    if offer_id:
        offer = next((o for o in offers_for(db, tenant_id, plan, today, offers) if str(o["id"]) == str(offer_id)), None)
        if offer is None:
            raise HTTPException(409, "That offer has ended or doesn't apply to this plan")
        if offer["kind"] == "bonus_months":
            bonus_m += offer["value"]
        elif offer["kind"] == "bonus_days":
            bonus_d += offer["value"]
        elif offer["kind"] == "percent_off":
            price = round(price * (100 - offer["value"]) / 100)
        else:
            price = max(0, price - offer["value"])

    desc = f"{plan['name']} ({plan_length(plan)})"
    plan_bonus = bonus_text(plan.get("bonus_months") or 0, plan.get("bonus_days") or 0)
    if plan_bonus:
        desc += f" + {plan_bonus}"
    if offer:
        desc += f", {offer['name']}: {offer_text(offer)}"
    labels = [x for x in [plan_bonus, offer and f"{offer['name']}: {offer_text(offer)}"] if x]
    return {
        "list_price_inr": plan["price_inr"],
        "price_inr": price,
        "discount_inr": plan["price_inr"] - price,
        "bonus_months": bonus_m,
        "bonus_days": bonus_d,
        "offer_id": str(offer["id"]) if offer else None,
        "offer_name": offer["name"] if offer else None,
        "description": desc,
        "bonus_label": "; ".join(labels),
    }


def public_offer(o: dict) -> dict:
    return {
        "id": str(o["id"]), "name": o["name"], "description": o["description"], "kind": o["kind"], "value": o["value"],
        "label": offer_text(o), "valid_until": o["valid_until"].isoformat() if o["valid_until"] else None,
    }


def validate_offer_payload(body: dict) -> None:
    if body["kind"] not in OFFER_KINDS:
        raise HTTPException(422, "Unknown offer type")
    if body["kind"] == "percent_off" and body["value"] > 90:
        raise HTTPException(422, "A percentage discount can be at most 90%")
    if body.get("valid_from") and body.get("valid_until") and body["valid_until"] < body["valid_from"]:
        raise HTTPException(422, "The offer must end after it starts")
