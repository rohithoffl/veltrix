"""Small helpers shared by the routers."""
import re
from datetime import date, datetime
from math import asin, cos, radians, sin, sqrt
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text


class GeoIn(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


def today_for(tz: str) -> date:
    """'Today' for the gym, not the server. Render runs in UTC."""
    return datetime.now(ZoneInfo(tz)).date()


def now_for(tz: str) -> datetime:
    return datetime.now(ZoneInfo(tz))


def parse_uuid(value: str) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid ID")


_PHONE_RE = re.compile(r"\D")


def normalise_phone(raw: str) -> str:
    """Accepts '98123 77788', '+91 98123-77788', '09812377788'. Returns 10 digits or raises 400."""
    digits = _PHONE_RE.sub("", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise HTTPException(422, "Enter a valid 10-digit Indian mobile number")
    return digits


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine distance in metres."""
    r = 6371000.0
    p1, p2 = radians(lat1), radians(lat2)
    dp = p2 - p1
    dl = radians(lon2 - lon1)
    a = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * r * asin(sqrt(a))


def check_at_gym(db, tenant_id: str, latitude: float, longitude: float) -> tuple[bool, int]:
    gym = db.execute(
        text("select latitude, longitude, radius_m from gym_locations where tenant_id = :t"),
        {"t": tenant_id},
    ).mappings().first()
    if gym is None:
        raise HTTPException(409, "The gym location has not been set up yet. Ask the gym owner.")
    d = distance_m(latitude, longitude, gym["latitude"], gym["longitude"])
    return d <= gym["radius_m"], round(d)


def require_at_gym(db, tenant_id: str, latitude: float, longitude: float) -> None:
    inside, metres = check_at_gym(db, tenant_id, latitude, longitude)
    if not inside:
        raise HTTPException(403, f"You are about {metres} m from the gym. Check in once you are inside.")


def require_user(db, tenant_id: str, user_id: str, role: str | None = None) -> dict:
    row = db.execute(
        text("select id, role, full_name, active from users where id = :u and tenant_id = :t"),
        {"u": user_id, "t": tenant_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Person not found in this gym")
    if role and row["role"] != role:
        raise HTTPException(400, f"That person is not a {role}")
    return dict(row)


def audit(db, tenant_id, actor_id, action: str, target: str = "", details: dict | None = None) -> None:
    import json

    db.execute(
        text("""
            insert into audit_log (tenant_id, actor_id, action, target, details)
            values (:t, :a, :ac, :tg, cast(:d as jsonb))
        """),
        {"t": tenant_id, "a": actor_id, "ac": action, "tg": target, "d": json.dumps(details or {}, default=str)},
    )


def rupees(paise: int) -> str:
    """12345678 -> '1,23,456.78' (Indian grouping)."""
    neg = paise < 0
    paise = abs(int(paise))
    whole, frac = divmod(paise, 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"{'-' if neg else ''}{s}.{frac:02d}"
