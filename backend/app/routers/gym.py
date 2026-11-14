"""Gym settings: business details, GST, geofence, membership plans."""
from datetime import date
from typing import Literal
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from ..common import GeoIn, audit, parse_uuid, today_for
from ..services.facilities import plan_facility_map
from ..services.billing import get_plan, plan_rate, tenant_tax
from ..services.offers import active_offers, bonus_text, offer_text, offers_for, period_end, plan_length, public_offer, quote, validate_offer_payload
from ..config import settings
from ..db import get_db
from ..tiers import effective_tier, require_feature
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
    streak_rest_days: int = Field(2, ge=0, le=3)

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
    kind: str = Field(..., pattern="^(membership|pt|activity)$")
    activity: str = Field("", max_length=40)           # label for activity packages: "Zumba", "Swimming"
    sessions: int | None = Field(None, ge=1, le=400)   # PT: one-to-one sessions included
    gst_rate: float | None = Field(None, ge=0, le=28)  # this package's GST %, empty = the gym's default
    duration_unit: Literal["months", "days"] = "months"
    duration_value: int = Field(..., ge=1, le=1100)
    bonus_months: int = Field(0, ge=0, le=24)
    bonus_days: int = Field(0, ge=0, le=365)
    price_inr: int = Field(..., ge=0, le=1_000_000)
    benefits: list[str] = Field(default_factory=list, max_length=8)
    description: str = Field("", max_length=300)
    active: bool = True
    sort: int = 0

    @field_validator("benefits")
    @classmethod
    def _benefits(cls, v):
        out = [b.strip() for b in v if b and b.strip()]
        if any(len(b) > 80 for b in out):
            raise ValueError("Each benefit must be 80 characters or fewer")
        return out

    def row(self) -> dict:
        if self.duration_unit == "months" and self.duration_value > 36:
            raise HTTPException(422, "A plan can be at most 36 months")
        if self.kind == "activity" and not self.activity.strip():
            raise HTTPException(422, "Say which activity this package is for, for example Zumba or Swimming")
        months = self.duration_value if self.duration_unit == "months" else None
        days = self.duration_value * 30 if months else self.duration_value
        return {
            "name": self.name.strip(), "kind": self.kind, "duration_days": days, "duration_months": months,
            "bonus_months": self.bonus_months, "bonus_days": self.bonus_days, "price_inr": self.price_inr,
            "benefits": self.benefits, "description": self.description.strip(), "active": self.active, "sort": self.sort,
            "activity": self.activity.strip() if self.kind == "activity" else "",
            "sessions": self.sessions if self.kind == "pt" else None, "gst_rate": self.gst_rate,
        }


class OfferIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    description: str = Field("", max_length=300)
    kind: Literal["bonus_months", "bonus_days", "percent_off", "flat_off"]
    value: int = Field(..., ge=1, le=100_000)
    plan_ids: list[str] = Field(default_factory=list, max_length=20)
    valid_from: date | None = None
    valid_until: date | None = None
    active: bool = True


@router.get("/settings")
def get_settings(user: User = AdminUser, db=Depends(get_db)):
    row = db.execute(
        text("""
            select code, name, phone, address, gstin, gst_rate, prices_include_gst, invoice_prefix,
                   timezone, autopilot_plans, platform_plan, tier, pro_until, streak_rest_days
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
        "enquiry_link": f"{settings.public_app_url}/enquire/{row['code']}",
        "payments_enabled": settings.payments_enabled,
    }


@router.put("/settings")
def put_settings(body: SettingsIn, user: User = AdminUser, db=Depends(get_db)):
    db.execute(
        text("""
            update tenants set name = :name, phone = :phone, address = :address, gstin = :gstin,
              gst_rate = :gst_rate, prices_include_gst = :prices_include_gst, invoice_prefix = :invoice_prefix,
              timezone = :timezone, autopilot_plans = :autopilot_plans,
              streak_rest_days = :streak_rest_days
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

PLAN_COLUMNS = """id, name, kind, duration_days, duration_months, bonus_months, bonus_days, benefits, description,
                  price_inr, active, sort, activity, sessions, gst_rate"""


def _plan_out(r) -> dict:
    d = dict(r)
    d["duration_unit"] = "months" if d["duration_months"] else "days"
    d["duration_value"] = d["duration_months"] or d["duration_days"]
    d["length"] = plan_length(d)
    d["bonus"] = bonus_text(d["bonus_months"], d["bonus_days"])
    d["benefits"] = list(d["benefits"] or [])
    d["gst_rate"] = float(d["gst_rate"]) if d["gst_rate"] is not None else None
    return d


def plans_with_offers(db, tenant_id: str, today, include_inactive: bool = False) -> list[dict]:
    rows = db.execute(
        text(f"""
            select {PLAN_COLUMNS} from membership_plans where tenant_id = :t {'' if include_inactive else 'and active'}
            order by kind, sort, duration_days
        """),
        {"t": tenant_id},
    ).mappings().all()
    out = []
    tax = tenant_tax(db, tenant_id)
    pool = active_offers(db, tenant_id)  # read once, not once per plan and per offer
    included = plan_facility_map(db, tenant_id)  # steam, sauna... per package (empty unless the gym uses facilities)
    for r in rows:
        p = _plan_out(r)
        p["effective_gst_rate"] = float(plan_rate(p, tax))
        p["facilities"] = included.get(str(p["id"]), [])
        p["offers"] = []
        for o in offers_for(db, tenant_id, p, today, pool):
            q = quote(db, tenant_id, p, str(o["id"]), today, pool)
            p["offers"].append({**public_offer(o), "price_inr": q["price_inr"],
                                "bonus_months": q["bonus_months"], "bonus_days": q["bonus_days"]})
        out.append(p)
    return out


@router.get("/plans")
def list_plans(include_inactive: bool = False, user: User = AnyUser, db=Depends(get_db)):
    return plans_with_offers(db, user.tenant_id, today_for(user.timezone), include_inactive and user.role == "admin")


@router.get("/plans/{plan_id}/quote")
def plan_quote(plan_id: str, offer_id: str | None = None, starts_on: date | None = None, user: User = AnyUser,
               db=Depends(get_db)):
    """Price, free time and end date for a plan, with an optional offer, if bought today (and started on `starts_on`)."""
    plan = get_plan(db, user.tenant_id, parse_uuid(plan_id))
    today = today_for(user.timezone)
    q = quote(db, user.tenant_id, plan, parse_uuid(offer_id) if offer_id else None, today)
    out = {**q, "ends_on_if_started_today": period_end(today, plan, q["bonus_months"], q["bonus_days"]).isoformat()}
    if starts_on:
        out["starts_on"] = starts_on.isoformat()
        out["ends_on"] = period_end(starts_on, plan, q["bonus_months"], q["bonus_days"]).isoformat()
    return out


@router.post("/plans", status_code=201)
def create_plan(body: PlanIn, user: User = AdminUser, db=Depends(get_db)):
    pid = db.execute(
        text("""
            insert into membership_plans (tenant_id, name, kind, duration_days, duration_months, bonus_months,
                                          bonus_days, price_inr, benefits, description, active, sort,
                                          activity, sessions, gst_rate)
            values (:t, :name, :kind, :duration_days, :duration_months, :bonus_months, :bonus_days, :price_inr,
                    :benefits, :description, :active, :sort, :activity, :sessions, :gst_rate) returning id
        """),
        {**body.row(), "t": user.tenant_id},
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
              duration_months = :duration_months, bonus_months = :bonus_months, bonus_days = :bonus_days,
              price_inr = :price_inr, benefits = :benefits, description = :description, active = :active, sort = :sort,
              activity = :activity, sessions = :sessions, gst_rate = :gst_rate
            where id = :id and tenant_id = :t returning id
        """),
        {**body.row(), "id": pid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Plan not found")
    audit(db, user.tenant_id, user.id, "plan.updated", pid, body.model_dump())
    db.commit()
    return {"ok": True}


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: str, user: User = AdminUser, db=Depends(get_db)):
    """Only a package nobody has bought can go. A sold one stays, because payments and invoices point at it; hide it instead."""
    pid = parse_uuid(plan_id)
    plan = db.execute(text("select name from membership_plans where id = :i and tenant_id = :t for update"),
                      {"i": pid, "t": user.tenant_id}).first()
    if plan is None:
        raise HTTPException(404, "Package not found")
    used = db.execute(
        text("select (select count(*) from subscriptions where plan_id = :i) + (select count(*) from payments where plan_id = :i)"),
        {"i": pid},
    ).scalar()
    if used:
        raise HTTPException(409, "This package has been sold, so it is kept for your payment records. Hide it instead and members will no longer see it.")
    db.execute(text("delete from membership_plans where id = :i and tenant_id = :t"), {"i": pid, "t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "plan.deleted", pid, {"name": plan[0]})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- offers

def _offer_row(body: OfferIn, db, tenant_id: str) -> dict:
    d = body.model_dump()
    validate_offer_payload(d)
    ids = [parse_uuid(x) for x in d["plan_ids"]]
    if ids:
        found = db.execute(
            text("select count(*) from membership_plans where tenant_id = :t and id = any(cast(:ids as uuid[]))"),
            {"t": tenant_id, "ids": ids},
        ).scalar()
        if found != len(set(ids)):
            raise HTTPException(422, "One of the chosen plans doesn't exist")
    d["plan_ids"] = ids
    d["name"] = d["name"].strip()
    return d


@router.get("/offers", dependencies=[Depends(require_feature("promotions"))])
def list_offers(user: User = AdminUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    rows = db.execute(
        text("""
            select o.*, (select count(*) from payments p where p.offer_id = o.id and p.status = 'paid') as times_used
            from offers o where o.tenant_id = :t order by o.active desc, o.created_at desc
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        d["plan_ids"] = [str(x) for x in d["plan_ids"]]
        d["label"] = offer_text(d)
        if not d["active"]:
            d["state"] = "paused"
        elif d["valid_until"] and d["valid_until"] < today:
            d["state"] = "ended"
        elif d["valid_from"] and d["valid_from"] > today:
            d["state"] = "scheduled"
        else:
            d["state"] = "live"
        out.append(d)
    return out


@router.post("/offers", status_code=201, dependencies=[Depends(require_feature("promotions"))])
def create_offer(body: OfferIn, user: User = AdminUser, db=Depends(get_db)):
    d = _offer_row(body, db, user.tenant_id)
    oid = db.execute(
        text("""
            insert into offers (tenant_id, name, description, kind, value, plan_ids, valid_from, valid_until, active)
            values (:t, :name, :description, :kind, :value, cast(:plan_ids as uuid[]), :valid_from, :valid_until, :active)
            returning id
        """),
        {**d, "t": user.tenant_id},
    ).scalar()
    audit(db, user.tenant_id, user.id, "offer.created", str(oid), body.model_dump())
    db.commit()
    return {"id": str(oid)}


@router.put("/offers/{offer_id}", dependencies=[Depends(require_feature("promotions"))])
def update_offer(offer_id: str, body: OfferIn, user: User = AdminUser, db=Depends(get_db)):
    oid = parse_uuid(offer_id)
    d = _offer_row(body, db, user.tenant_id)
    found = db.execute(
        text("""
            update offers set name = :name, description = :description, kind = :kind, value = :value,
              plan_ids = cast(:plan_ids as uuid[]), valid_from = :valid_from, valid_until = :valid_until, active = :active
            where id = :id and tenant_id = :t returning id
        """),
        {**d, "id": oid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Offer not found")
    audit(db, user.tenant_id, user.id, "offer.updated", oid, body.model_dump())
    db.commit()
    return {"ok": True}


# The colour scheme is set only by the Veltrix team (platform console), not by gym staff.


@router.delete("/offers/{offer_id}", dependencies=[Depends(require_feature("promotions"))])
def delete_offer(offer_id: str, user: User = AdminUser, db=Depends(get_db)):
    """Old payments keep their amounts; they just stop pointing at the offer."""
    oid = parse_uuid(offer_id)
    gone = db.execute(text("delete from offers where id = :i and tenant_id = :t returning name"), {"i": oid, "t": user.tenant_id}).first()
    if gone is None:
        raise HTTPException(404, "Offer not found")
    audit(db, user.tenant_id, user.id, "offer.deleted", oid, {"name": gone[0]})
    db.commit()
    return {"ok": True}
