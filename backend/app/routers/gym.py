"""Gym settings: business details, GST, geofence, membership plans."""
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from ..common import GeoIn, audit, parse_uuid
from ..config import settings
from ..db import get_db
from ..tiers import effective_tier
from ..security import AdminUser, AnyUser, User

router = APIRouter(prefix="/gym", tags=["gym"])

GSTIN_PATTERN = r"^$|^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"


class SettingsIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field("", max_length=30)
    address: str = Field("", max_length=300)
    gstin: str = Field("", pattern=GSTIN_PATTERN)
    gst_rate: float = Field(18, ge=0, le=28)
    prices_include_gst: bool = True
    invoice_prefix: str = Field("VX", pattern=r"^[A-Z0-9]{1,8}$")
    timezone: str = "Asia/Kolkata"
    autopilot_plans: bool = True

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        if v not in available_timezones():
            raise ValueError("Unknown time zone")
        return v

    @field_validator("gstin", mode="before")
    @classmethod
    def _upper(cls, v):
        return (v or "").strip().upper()


class LocationIn(GeoIn):
    name: str = Field(..., min_length=1, max_length=100)
    radius_m: int = Field(60, ge=20, le=1000)


class PlanIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    kind: str = Field(..., pattern="^(membership|pt)$")
    duration_days: int = Field(..., ge=1, le=1100)
    price_inr: int = Field(..., ge=0, le=1_000_000)
    active: bool = True
    sort: int = 0


@router.get("/settings")
def get_settings(user: User = AdminUser, db=Depends(get_db)):
    row = db.execute(
        text("""
            select code, name, phone, address, gstin, gst_rate, prices_include_gst, invoice_prefix,
                   timezone, autopilot_plans, platform_plan, tier, pro_until
            from tenants where id = :t
        """),
        {"t": user.tenant_id},
    ).mappings().first()
    loc = db.execute(
        text("select name, latitude, longitude, radius_m from gym_locations where tenant_id = :t"),
        {"t": user.tenant_id},
    ).mappings().first()
    return {
        **dict(row),
        "gst_rate": float(row["gst_rate"]),
        "location": dict(loc) if loc else None,
        "effective_tier": effective_tier(row["tier"], row["pro_until"], row["timezone"]),
        "join_link": f"{settings.public_app_url}/join/{row['code']}",
        "payments_enabled": settings.payments_enabled,
    }


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = AdminUser, db=Depends(get_db)):
    db.execute(
        text("""
            update tenants set name = :name, phone = :phone, address = :address, gstin = :gstin,
              gst_rate = :gst_rate, prices_include_gst = :prices_include_gst, invoice_prefix = :invoice_prefix,
              timezone = :timezone, autopilot_plans = :autopilot_plans
            where id = :t
        """),
        {**body.model_dump(), "t": user.tenant_id},
    )
    audit(db, user.tenant_id, user.id, "gym.settings_updated")
    db.commit()
    return {"ok": True}


@router.put("/location")
def put_location(body: LocationIn, user: User = AdminUser, db=Depends(get_db)):
    db.execute(
        text("""
            insert into gym_locations (tenant_id, name, latitude, longitude, radius_m)
            values (:t, :n, :la, :lo, :r)
            on conflict (tenant_id) do update set name = excluded.name, latitude = excluded.latitude,
              longitude = excluded.longitude, radius_m = excluded.radius_m
        """),
        {"t": user.tenant_id, "n": body.name.strip(), "la": body.latitude, "lo": body.longitude, "r": body.radius_m},
    )
    audit(db, user.tenant_id, user.id, "gym.location_updated")
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- plans

@router.get("/plans")
def list_plans(include_inactive: bool = False, user: User = AnyUser, db=Depends(get_db)):
    show_all = include_inactive and user.role == "admin"
    rows = db.execute(
        text(f"""
            select id, name, kind, duration_days, price_inr, active, sort
            from membership_plans where tenant_id = :t {'' if show_all else 'and active'}
            order by kind, sort, duration_days
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/plans", status_code=201)
def create_plan(body: PlanIn, user: User = AdminUser, db=Depends(get_db)):
    pid = db.execute(
        text("""
            insert into membership_plans (tenant_id, name, kind, duration_days, price_inr, active, sort)
            values (:t, :name, :kind, :duration_days, :price_inr, :active, :sort) returning id
        """),
        {**body.model_dump(), "t": user.tenant_id},
    ).scalar()
    audit(db, user.tenant_id, user.id, "plan.created", str(pid), body.model_dump())
    db.commit()
    return {"id": str(pid)}


@router.put("/plans/{plan_id}")
def update_plan(plan_id: str, body: PlanIn, user: User = AdminUser, db=Depends(get_db)):
    pid = parse_uuid(plan_id)
    found = db.execute(
        text("""
            update membership_plans set name = :name, kind = :kind, duration_days = :duration_days,
              price_inr = :price_inr, active = :active, sort = :sort
            where id = :id and tenant_id = :t returning id
        """),
        {**body.model_dump(), "id": pid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Plan not found")
    audit(db, user.tenant_id, user.id, "plan.updated", pid, body.model_dump())
    db.commit()
    return {"ok": True}
