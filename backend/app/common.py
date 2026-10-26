from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from .config import settings


class GeoIn(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


def today_local() -> date:
    """'Today' for the gym, not the server. Render runs in UTC, so this matters."""
    return datetime.now(ZoneInfo(settings.gym_timezone)).date()


def parse_uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError):
        raise HTTPException(400, "Invalid ID")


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
        raise HTTPException(409, "The gym location has not been set up yet. Ask an admin.")
    d = distance_m(latitude, longitude, gym["latitude"], gym["longitude"])
    return d <= gym["radius_m"], round(d)


def require_at_gym(db, tenant_id: str, latitude: float, longitude: float) -> None:
    inside, metres = check_at_gym(db, tenant_id, latitude, longitude)
    if not inside:
        raise HTTPException(403, f"You are about {metres} m away from the gym. Please be inside the gym to continue.")


def require_user_role(db, tenant_id: str, user_id: str, role: str) -> None:
    found = db.execute(
        text("select role from users where id = :u and tenant_id = :t"),
        {"u": user_id, "t": tenant_id},
    ).scalar()
    if found is None:
        raise HTTPException(404, "User not found in this gym")
    if found != role:
        raise HTTPException(400, f"That user is not a {role}")


def grant_membership(db, tenant_id: str, user_id: str, days: int) -> date:
    """Extend from the current expiry if still active, otherwise from today."""
    today = today_local()
    current = db.execute(
        text("select valid_until from memberships where user_id = :u for update"),
        {"u": user_id},
    ).scalar()
    start = max(current or today, today)
    new_until = start + timedelta(days=days)
    db.execute(
        text("""
            insert into memberships (user_id, tenant_id, valid_until) values (:u, :t, :v)
            on conflict (user_id) do update set valid_until = excluded.valid_until
        """),
        {"u": user_id, "t": tenant_id, "v": new_until},
    )
    return new_until
