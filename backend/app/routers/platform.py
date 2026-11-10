"""
Veltrix's own console: onboard gyms, run trials and subscriptions, switch modules per gym, see how each gym is
doing (payments, usage, errors), open a gym as its owner for support, and watch the platform itself.

Everything here needs a Veltrix platform account. Gym staff and members can never reach it.
"""
import json
import logging
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import audit, parse_uuid
from ..config import settings
from ..db import get_db
from ..security import create_token, current_platform_admin
from ..services.gamification import add_default_rewards
from ..services.monitoring import security_event, uptime_summary
from ..services.people import create_person
from ..themes import clean_theme
from ..tiers import MODULE_CATALOG, clean_modules, resolve

router = APIRouter(prefix="/platform", tags=["platform"])
log = logging.getLogger("veltrix.platform")
Platform = Depends(current_platform_admin)
IST = ZoneInfo("Asia/Kolkata")

# Starter packages for a new gym: (name, kind, months, price, sort, bonus_months, benefits). The owner edits them.
DEFAULT_PLANS = [
    ("Monthly", "membership", 1, 1500, 1, 0, []),
    ("Quarterly", "membership", 3, 4000, 2, 0, []),
    ("Half-yearly", "membership", 6, 7500, 3, 0, ["1 free diet consultation"]),
    ("Annual", "membership", 12, 13000, 4, 1, ["1 month free", "2 guest passes"]),
    ("PT: 12 sessions / month", "pt", 1, 6000, 5, 0, ["12 one-to-one sessions"]),
]


def today_ist() -> date:
    return datetime.now(IST).date()


class GymIn(BaseModel):
    code: str = Field(..., pattern=r"^[a-z0-9][a-z0-9-]{2,29}$")
    name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field("", max_length=30)
    address: str = Field("", max_length=300)
    owner_name: str = Field(..., min_length=1, max_length=100)
    owner_email: str = Field(..., max_length=160)
    owner_password: str = Field(..., min_length=8, max_length=72)
    platform_plan: str = Field("trial", max_length=40)
    tier: str = Field("pro", pattern="^(free|pro)$")
    pro_days: int | None = Field(14, ge=1, le=1100)  # Pro for this many days (a trial); None = no end date
    monthly_fee_inr: int = Field(0, ge=0, le=10_000_000)
    theme: str = Field("veltrix", max_length=20)
    theme_a: str | None = Field(None, max_length=7)
    theme_b: str | None = Field(None, max_length=7)
    modules: dict[str, bool] = Field(default_factory=dict)


class GymPatch(BaseModel):
    """Everything about a gym that the Veltrix team can change. Fields left out stay as they are."""
    active: bool | None = None
    platform_plan: str | None = Field(None, max_length=40)
    platform_notes: str | None = Field(None, max_length=2000)
    tier: str | None = Field(None, pattern="^(free|pro)$")
    pro_until: date | None = None
    clear_pro_until: bool = False
    theme: str | None = Field(None, max_length=20)
    theme_a: str | None = Field(None, max_length=7)
    theme_b: str | None = Field(None, max_length=7)
    monthly_fee_inr: int | None = Field(None, ge=0, le=10_000_000)
    paid_until: date | None = None
    # The gym's own business details and rules, so the Veltrix team can set a gym up fully.
    name: str | None = Field(None, min_length=2, max_length=120)
    phone: str | None = Field(None, max_length=30)
    address: str | None = Field(None, max_length=300)
    gstin: str | None = Field(None, pattern=r"^$|^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
    gst_rate: float | None = Field(None, ge=0, le=28)
    prices_include_gst: bool | None = None
    invoice_prefix: str | None = Field(None, pattern=r"^[A-Z0-9]{1,8}$")
    autopilot_plans: bool | None = None
    streak_rest_days: int | None = Field(None, ge=0, le=3)


class LifecycleIn(BaseModel):
    action: Literal["start_trial", "extend_trial", "subscribe", "suspend", "reactivate", "close"]
    days: int | None = Field(None, ge=1, le=365)             # start_trial / extend_trial
    plan: str = Field("standard", max_length=40)             # subscribe: the Veltrix plan label
    tier: str = Field("pro", pattern="^(free|pro)$")         # subscribe
    monthly_fee_inr: int | None = Field(None, ge=0, le=10_000_000)
    paid_until: date | None = None
    note: str = Field("", max_length=300)


class VeltrixPaymentIn(BaseModel):
    amount_inr: int = Field(..., ge=1, le=10_000_000)
    paid_on: date | None = None
    period_from: date | None = None
    period_to: date | None = None
    method: Literal["bank", "upi", "cash", "card", "razorpay", "other"] = "bank"
    reference: str = Field("", max_length=120)
    note: str = Field("", max_length=300)
    extend_paid_until: bool = True

    @field_validator("period_to")
    @classmethod
    def _order(cls, v, info):
        start = info.data.get("period_from")
        if v and start and v < start:
            raise ValueError("The period can't end before it starts")
        return v


class ModulesIn(BaseModel):
    # true = on, false = off, missing/null = follow the gym's tier
    modules: dict[str, bool | None]


class ImpersonateIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)


# ---------------------------------------------------------------- lists and detail

GYM_SELECT = """
  with act as (
    select tenant_id, max(ts) as last_activity from (
      select tenant_id, last_login_at as ts from users where last_login_at is not null
      union all select tenant_id, entered_at from attendance_sessions where entered_at > now() - interval '60 days'
      union all select tenant_id, created_at from payments where created_at > now() - interval '60 days'
    ) x group by tenant_id
  ), use7 as (
    select tenant_id, sum(requests) as requests_7d, sum(errors) as errors_7d, sum(slow) as slow_7d
    from usage_daily where day > (now() at time zone 'Asia/Kolkata')::date - 7 group by tenant_id
  )
  select t.id, t.code, t.name, t.active, t.lifecycle, t.platform_plan, t.tier, t.pro_until, t.platform_notes,
    t.created_at, t.theme, t.theme_a, t.theme_b, t.trial_started_on, t.trial_ends_on, t.subscribed_on, t.paid_until,
    t.monthly_fee_inr, t.modules, t.timezone,
    (select l.etag from gym_logos l where l.tenant_id = t.id) as logo_v,
    (select count(*) from users u where u.tenant_id = t.id and u.role = 'member' and u.active) as members,
    (select count(distinct s.user_id) from subscriptions s
       where s.tenant_id = t.id and s.kind = 'membership' and s.status = 'active'
         and (now() at time zone t.timezone)::date between s.starts_on and s.ends_on) as active_members,
    (select count(*) from users u where u.tenant_id = t.id and u.role = 'trainer' and u.active) as trainers,
    (select coalesce(sum(p.amount_paise), 0) from payments p
       where p.tenant_id = t.id and p.status = 'paid' and p.paid_at >= date_trunc('month', now())) as revenue_month_paise,
    act.last_activity, coalesce(use7.requests_7d, 0) as requests_7d, coalesce(use7.errors_7d, 0) as errors_7d,
    coalesce(use7.slow_7d, 0) as slow_7d
  from tenants t left join act on act.tenant_id = t.id left join use7 on use7.tenant_id = t.id
"""


def _health(g: dict, today: date) -> str:
    """One word for the console: what needs the Veltrix team's attention about this gym."""
    if g["lifecycle"] in ("suspended", "closed"):
        return g["lifecycle"]
    if g["lifecycle"] == "trial":
        end = g["trial_ends_on"] or g["pro_until"]
        return "trial_ended" if end and end < today else "trial"
    if g["paid_until"] and g["paid_until"] < today:
        return "overdue"
    return "paying"


def _active_recently(g: dict, days: int = 7) -> bool:
    last = g["last_activity"]
    return bool(last and last > datetime.now(last.tzinfo) - timedelta(days=days))


def _gym_out(r, today: date) -> dict:
    g = dict(r)
    g["health"] = _health(g, today)
    g["using"] = _active_recently(g)
    g["error_rate_pct"] = round(100 * g["errors_7d"] / g["requests_7d"], 2) if g["requests_7d"] else 0
    g["modules"] = clean_modules(g["modules"])
    if g["lifecycle"] == "trial":
        end = g["trial_ends_on"] or g["pro_until"]
        g["trial_days_left"] = (end - today).days if end else None
    return g


@router.get("/gyms")
def list_gyms(lifecycle: str | None = Query(None, pattern="^(trial|subscribed|suspended|closed)$"),
              admin=Platform, db=Depends(get_db)):
    where = "where t.lifecycle = :lc" if lifecycle else ""
    rows = db.execute(text(f"{GYM_SELECT} {where} order by t.created_at desc"),
                      {"lc": lifecycle} if lifecycle else {}).mappings().all()
    today = today_ist()
    return [_gym_out(r, today) for r in rows]


def _one_gym(db, gym_id: str) -> dict:
    row = db.execute(text(f"{GYM_SELECT} where t.id = :id"), {"id": gym_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "Gym not found")
    return _gym_out(row, today_ist())


@router.get("/gyms/{gym_id}")
def gym_detail(gym_id: str, admin=Platform, db=Depends(get_db)):
    gid = parse_uuid(gym_id)
    g = _one_gym(db, gid)
    biz = db.execute(text("""
        select phone, address, gstin, gst_rate, prices_include_gst, invoice_prefix, autopilot_plans, streak_rest_days
        from tenants where id = :t"""), {"t": gid}).mappings().first()
    g["business"] = {**dict(biz), "gst_rate": float(biz["gst_rate"])}
    from ..tiers import effective_tier
    tier = effective_tier(g["tier"], g["pro_until"], g["timezone"])
    on = resolve(tier, g["modules"])
    g["module_states"] = [
        {**m, "on": m["key"] in on, "override": g["modules"].get(m["key"])} for m in MODULE_CATALOG
    ]
    g["effective_tier"] = tier
    return g


# ---------------------------------------------------------------- create and edit

@router.post("/gyms", status_code=201)
def create_gym(body: GymIn, admin=Platform, db=Depends(get_db)):
    look = clean_theme(body.theme, body.theme_a, body.theme_b)
    today = today_ist()
    is_trial = body.platform_plan == "trial"
    pro_until = today + timedelta(days=body.pro_days) if body.tier == "pro" and body.pro_days else None
    try:
        with db.begin_nested():
            tenant_id = db.execute(
                text("""insert into tenants (code, name, phone, address, platform_plan, tier, pro_until, theme, theme_a, theme_b,
                                             lifecycle, trial_started_on, trial_ends_on, subscribed_on, monthly_fee_inr, modules)
                        values (:c, :n, :p, :a, :pp, :tier, :pu, :theme, :theme_a, :theme_b,
                                :lc, :ts, :te, :so, :fee, cast(:mods as jsonb)) returning id"""),
                {"c": body.code, "n": body.name.strip(), "p": body.phone, "a": body.address, "pp": body.platform_plan,
                 "tier": body.tier, "pu": pro_until, **look, "lc": "trial" if is_trial else "subscribed",
                 "ts": today, "te": pro_until if is_trial else None, "so": None if is_trial else today,
                 "fee": body.monthly_fee_inr, "mods": json.dumps(clean_modules(body.modules))},
            ).scalar()
    except IntegrityError:
        raise HTTPException(409, "That gym code is taken. Pick another.")
    tenant_id = str(tenant_id)
    owner = create_person(db, tenant_id, role="admin", full_name=body.owner_name, email=body.owner_email,
                          secret=body.owner_password)
    for name, kind, months, price, sort, bonus, benefits in DEFAULT_PLANS:
        db.execute(
            text("""insert into membership_plans (tenant_id, name, kind, duration_days, duration_months, price_inr, sort,
                                                  bonus_months, benefits, sessions)
                    values (:t, :n, :k, :d, :m, :p, :s, :b, :bf, :ses)"""),
            {"t": tenant_id, "n": name, "k": kind, "d": months * 30, "m": months, "p": price, "s": sort, "b": bonus,
             "bf": benefits, "ses": 12 if kind == "pt" else None},
        )
    add_default_rewards(db, tenant_id)
    audit(db, tenant_id, None, "platform.gym_created", body.code, {"by": admin.email})
    db.commit()
    return {"id": tenant_id, "code": body.code, "owner_id": owner["id"]}


PATCH_COLUMNS = {
    "active", "platform_plan", "platform_notes", "tier", "pro_until", "monthly_fee_inr", "paid_until", "name", "phone",
    "address", "gstin", "gst_rate", "prices_include_gst", "invoice_prefix", "autopilot_plans", "streak_rest_days",
}


@router.patch("/gyms/{gym_id}")
def update_gym(gym_id: str, body: GymPatch, admin=Platform, db=Depends(get_db)):
    gid = parse_uuid(gym_id)
    raw = body.model_dump(exclude_none=True)
    changes = {k: v for k, v in raw.items() if k in PATCH_COLUMNS}
    if raw.get("clear_pro_until"):
        changes["pro_until"] = None
    look = None
    if "theme" in raw:
        look = clean_theme(raw["theme"], raw.get("theme_a"), raw.get("theme_b"))
        changes.update(look)
    if not changes:
        raise HTTPException(400, "Nothing to update")
    sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys are filtered against PATCH_COLUMNS or come from clean_theme
    found = db.execute(text(f"update tenants set {sets} where id = :id returning id"), {**changes, "id": gid}).first()
    if found is None:
        raise HTTPException(404, "Gym not found")
    audit(db, gid, None, "platform.gym_updated", gid, {"by": admin.email, **{k: str(v) for k, v in changes.items()}})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- trial and subscription control

class DeleteGymIn(BaseModel):
    confirm_code: str = Field(..., max_length=60)


@router.delete("/gyms/{gym_id}")
def delete_gym(gym_id: str, body: DeleteGymIn, admin=Platform, db=Depends(get_db)):
    """
    Permanently removes a gym and everything in it: members, payments, invoices, plans, photos. Invoices Veltrix issued to the gym
    (veltrix_invoices) are kept as Veltrix's own tax records. Only a gym that is
    already Closed can be deleted, and the gym code must be typed to confirm. Take a backup first; this cannot be undone.
    """
    gid = parse_uuid(gym_id)
    g = db.execute(text("select code, name, lifecycle from tenants where id = :i for update"), {"i": gid}).mappings().first()
    if g is None:
        raise HTTPException(404, "Gym not found")
    if g["lifecycle"] != "closed":
        raise HTTPException(409, "Close the gym first. Only a closed gym can be deleted.")
    if body.confirm_code.strip().lower() != g["code"]:
        raise HTTPException(422, "The gym code does not match.")
    db.execute(text("delete from tenants where id = :i"), {"i": gid})  # every table keyed by tenant cascades
    db.commit()
    log.warning("gym deleted by the Veltrix team: code=%s name=%s by=%s", g["code"], g["name"], admin.email)
    return {"ok": True}


@router.post("/gyms/{gym_id}/lifecycle")
def change_lifecycle(gym_id: str, body: LifecycleIn, admin=Platform, db=Depends(get_db)):
    """
    Trial and subscription control.
      start_trial   Pro features for `days`, the gym sits in the Trial list with its dates.
      extend_trial  Adds `days` to a running (or just ended) trial.
      subscribe     Moves a trial (or a paused gym) to the paid list: plan label, tier, monthly fee, paid-until.
      suspend       Pauses the gym: nobody can sign in. Nothing is deleted.
      reactivate    Lets a paused or closed gym sign in again.
      close         Ends the relationship: signed out, kept for the records.
    """
    gid = parse_uuid(gym_id)
    g = db.execute(text("""select lifecycle, trial_ends_on, pro_until, subscribed_on, monthly_fee_inr, paid_until
                           from tenants where id = :t for update"""), {"t": gid}).mappings().first()
    if g is None:
        raise HTTPException(404, "Gym not found")
    today = today_ist()
    sets: dict = {}
    a = body.action
    if a in ("start_trial", "extend_trial"):
        days = body.days or 14
        if a == "extend_trial":
            if g["lifecycle"] != "trial":
                raise HTTPException(409, "Only a gym on trial can have its trial extended")
            base = max(g["trial_ends_on"] or today, today)
            sets = {"trial_ends_on": base + timedelta(days=days)}
        else:
            if g["lifecycle"] == "subscribed":
                raise HTTPException(409, "This gym already has a paid subscription")
            sets = {"lifecycle": "trial", "trial_started_on": today, "trial_ends_on": today + timedelta(days=days),
                    "platform_plan": "trial", "active": True}
        sets.update(tier="pro", pro_until=sets["trial_ends_on"])
    elif a == "subscribe":
        if g["lifecycle"] == "closed":
            raise HTTPException(409, "Reactivate this gym before subscribing it")
        sets = {"lifecycle": "subscribed", "subscribed_on": g["subscribed_on"] or today, "active": True,
                "platform_plan": body.plan, "tier": body.tier,
                "pro_until": body.paid_until if body.tier == "pro" else None,
                "paid_until": body.paid_until}
        if body.monthly_fee_inr is not None:
            sets["monthly_fee_inr"] = body.monthly_fee_inr
    elif a == "suspend":
        sets = {"lifecycle": "suspended", "active": False}
    elif a == "reactivate":
        if g["lifecycle"] not in ("suspended", "closed"):
            raise HTTPException(409, "This gym is already active")
        sets = {"lifecycle": "subscribed" if g["subscribed_on"] else "trial", "active": True}
    elif a == "close":
        sets = {"lifecycle": "closed", "active": False}
    cols = ", ".join(f"{k} = :{k}" for k in sets)  # keys are fixed above
    db.execute(text(f"update tenants set {cols} where id = :id"), {**sets, "id": gid})
    if a in ("suspend", "close"):  # signs everyone out straight away, not just at the next token expiry
        db.execute(text("update users set token_version = token_version + 1 where tenant_id = :t"), {"t": gid})
    audit(db, gid, None, f"platform.lifecycle.{a}", gid,
          {"by": admin.email, "note": body.note, **{k: str(v) for k, v in sets.items()}})
    db.commit()
    return _one_gym(db, gid)


# ---------------------------------------------------------------- what each gym pays Veltrix

@router.get("/gyms/{gym_id}/payments")
def gym_payments(gym_id: str, admin=Platform, db=Depends(get_db)):
    rows = db.execute(text("""
        select id, amount_inr, paid_on, period_from, period_to, method, reference, note, recorded_by, created_at
        from platform_payments where tenant_id = :t order by paid_on desc, created_at desc limit 100
    """), {"t": parse_uuid(gym_id)}).mappings().all()
    return [dict(r) for r in rows]


def record_gym_payment(db, gid: str, body: VeltrixPaymentIn, by: str) -> str:
    """Saves a payment from a gym and moves "paid until". The caller commits. Also used when an invoice is marked paid."""
    if db.execute(text("select 1 from tenants where id = :t"), {"t": gid}).first() is None:
        raise HTTPException(404, "Gym not found")
    pid = db.execute(text("""
        insert into platform_payments (tenant_id, amount_inr, paid_on, period_from, period_to, method, reference, note, recorded_by)
        values (:t, :a, :d, :pf, :pt, :m, :r, :n, :by) returning id
    """), {"t": gid, "a": body.amount_inr, "d": body.paid_on or today_ist(), "pf": body.period_from, "pt": body.period_to,
           "m": body.method, "r": body.reference.strip(), "n": body.note.strip(), "by": by}).scalar()
    if body.extend_paid_until and body.period_to:
        db.execute(text("update tenants set paid_until = greatest(coalesce(paid_until, :d), :d) where id = :t"),
                   {"t": gid, "d": body.period_to})
    audit(db, gid, None, "platform.payment_recorded", str(pid), {"by": by, "amount_inr": body.amount_inr})
    return str(pid)


@router.post("/gyms/{gym_id}/payments", status_code=201)
def add_gym_payment(gym_id: str, body: VeltrixPaymentIn, admin=Platform, db=Depends(get_db)):
    pid = record_gym_payment(db, parse_uuid(gym_id), body, admin.email)
    db.commit()
    return {"id": pid}


# ---------------------------------------------------------------- modules per gym

@router.put("/gyms/{gym_id}/modules")
def set_modules(gym_id: str, body: ModulesIn, admin=Platform, db=Depends(get_db)):
    """Switch single modules on or off for one gym. A null value removes the switch (the tier decides again)."""
    gid = parse_uuid(gym_id)
    unknown = [k for k in body.modules if k not in {m["key"] for m in MODULE_CATALOG}]
    if unknown:
        raise HTTPException(422, f"Unknown module: {', '.join(sorted(unknown))}")
    row = db.execute(text("select modules from tenants where id = :t for update"), {"t": gid}).first()
    if row is None:
        raise HTTPException(404, "Gym not found")
    current = clean_modules(row[0])
    for key, value in body.modules.items():
        if value is None:
            current.pop(key, None)
        else:
            current[key] = value
    db.execute(text("update tenants set modules = cast(:m as jsonb) where id = :t"),
               {"m": json.dumps(current), "t": gid})
    audit(db, gid, None, "platform.modules_changed", gid, {"by": admin.email, "modules": current})
    db.commit()
    return {"modules": current}


# ---------------------------------------------------------------- revenue and usage overview

@router.get("/overview")
def overview(admin=Platform, db=Depends(get_db)):
    """How many gyms are paying, on trial, really using Veltrix, and what is coming in."""
    today = today_ist()
    rows = db.execute(text(f"{GYM_SELECT} order by t.created_at desc")).mappings().all()
    gyms = [_gym_out(r, today) for r in rows]
    counts = {k: sum(1 for g in gyms if g["lifecycle"] == k) for k in ("trial", "subscribed", "suspended", "closed")}
    live = [g for g in gyms if g["lifecycle"] in ("trial", "subscribed") and g["active"]]
    month_start = today.replace(day=1)
    fy_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    cash = db.execute(text("""
        select coalesce(sum(amount_inr) filter (where paid_on >= :m), 0) as month,
               coalesce(sum(amount_inr) filter (where paid_on >= :f), 0) as fy,
               coalesce(sum(amount_inr), 0) as all_time
        from platform_payments"""), {"m": month_start, "f": fy_start}).mappings().first()
    by_month = db.execute(text("""
        select to_char(date_trunc('month', paid_on), 'YYYY-MM') as month, sum(amount_inr) as amount_inr
        from platform_payments where paid_on >= :s group by 1 order by 1"""),
        {"s": (month_start - timedelta(days=330)).replace(day=1)}).mappings().all()
    trials = sorted((g for g in gyms if g["lifecycle"] == "trial" and g["active"]),
                    key=lambda g: g.get("trial_days_left") if g.get("trial_days_left") is not None else 9999)
    return {
        "today": today.isoformat(),
        "counts": counts,
        "total_gyms": len(gyms),
        "paying": sum(1 for g in gyms if g["health"] == "paying"),
        "overdue": [_brief(g) for g in gyms if g["health"] == "overdue"],
        "mrr_inr": sum(g["monthly_fee_inr"] for g in gyms if g["lifecycle"] == "subscribed" and g["active"]),
        "collected_inr": {"month": int(cash["month"]), "financial_year": int(cash["fy"]), "all_time": int(cash["all_time"])},
        "collected_by_month": [dict(r) for r in by_month],
        "trials": [_brief(g) for g in trials],
        "trials_ending_soon": [_brief(g) for g in trials if g.get("trial_days_left") is not None and g["trial_days_left"] <= 7],
        "using_7d": sum(1 for g in live if g["using"]),
        "live_gyms": len(live),
        "dormant": [_brief(g) for g in live if not g["using"]],
        "uptime": uptime_summary(db, 30),
    }


def _brief(g: dict) -> dict:
    keys = ("id", "code", "name", "lifecycle", "health", "tier", "trial_ends_on", "trial_days_left", "paid_until",
            "monthly_fee_inr", "last_activity", "members", "active_members")
    return {k: g.get(k) for k in keys}


# ---------------------------------------------------------------- client tracker

@router.get("/gyms/{gym_id}/tracker")
def gym_tracker(gym_id: str, days: int = Query(30, ge=7, le=90), admin=Platform, db=Depends(get_db)):
    """One gym in depth: what it pays, how it is used, how the app performs for it, and what happened."""
    gid = parse_uuid(gym_id)
    g = _one_gym(db, gid)
    today = today_ist()
    since = today - timedelta(days=days)
    usage = db.execute(text("""
        select day, requests, errors, slow, total_ms, max_ms from usage_daily
        where tenant_id = :t and day > :s order by day"""), {"t": gid, "s": since}).mappings().all()
    req = sum(u["requests"] for u in usage)
    err = sum(u["errors"] for u in usage)
    slow = sum(u["slow"] for u in usage)
    total_ms = sum(u["total_ms"] for u in usage)
    series = [{"day": u["day"].isoformat(), "requests": u["requests"], "errors": u["errors"],
               "avg_ms": round(u["total_ms"] / u["requests"]) if u["requests"] else 0} for u in usage]
    people = db.execute(text("""
        select count(*) filter (where role = 'member' and active) as members,
               count(*) filter (where role = 'member' and last_login_at > now() - interval '7 days') as members_login_7d,
               count(*) filter (where role = 'member' and last_login_at > now() - interval '30 days') as members_login_30d,
               count(*) filter (where role in ('admin', 'trainer') and last_login_at > now() - interval '7 days') as staff_login_7d,
               count(*) filter (where role in ('admin', 'trainer') and active) as staff
        from users where tenant_id = :t"""), {"t": gid}).mappings().first()
    floor = db.execute(text("""
        select count(*) as sessions, count(distinct user_id) as people, coalesce(sum(app_seconds), 0) as app_seconds,
               count(*) filter (where qualified) as counted_days
        from attendance_sessions where tenant_id = :t and session_date > :s"""), {"t": gid, "s": since}).mappings().first()
    money = db.execute(text("""
        select coalesce(sum(amount_paise) filter (where status = 'paid'), 0) as paid_paise,
               count(*) filter (where status = 'paid') as paid_count,
               count(*) filter (where status in ('amount_mismatch', 'paid_stock_issue', 'refund_failed')) as problems
        from payments where tenant_id = :t and paid_at > now() - make_interval(days => :d)"""),
        {"t": gid, "d": days}).mappings().first()
    veltrix_paid = db.execute(text("""
        select id, amount_inr, paid_on, period_from, period_to, method, reference from platform_payments
        where tenant_id = :t order by paid_on desc limit 12"""), {"t": gid}).mappings().all()
    events = db.execute(text("""
        select kind, ip, detail, created_at from security_events where tenant_id = :t
        order by created_at desc limit 30"""), {"t": gid}).mappings().all()
    log = db.execute(text("""
        select action, target, created_at from audit_log where tenant_id = :t order by created_at desc limit 40"""),
        {"t": gid}).mappings().all()
    return {
        "gym": g,
        "usage": {
            "days": days, "requests": req, "errors": err, "slow": slow,
            "error_rate_pct": round(100 * err / req, 2) if req else 0,
            "avg_ms": round(total_ms / req) if req else None,
            "max_ms": max((u["max_ms"] for u in usage), default=0),
            "series": series,
        },
        "people": dict(people),
        "floor": {**dict(floor), "app_minutes": int(floor["app_seconds"] // 60)},
        "member_payments": {**dict(money), "paid_inr": int(money["paid_paise"] // 100)},
        "veltrix_payments": [dict(p) for p in veltrix_paid],
        "security_events": [dict(e) for e in events],
        "activity_log": [dict(a) for a in log],
        "note": "Request counts start from the day monitoring was switched on. They are refreshed about once a minute.",
    }


@router.get("/monitoring")
def platform_monitoring(days: int = Query(7, ge=1, le=60), admin=Platform, db=Depends(get_db)):
    """The platform as a whole: uptime, errors and slow requests per gym, and the latest security events."""
    today = today_ist()
    per_gym = db.execute(text("""
        select t.id, t.code, t.name, sum(u.requests) as requests, sum(u.errors) as errors, sum(u.slow) as slow,
               case when sum(u.requests) > 0 then round(sum(u.total_ms)::numeric / sum(u.requests)) end as avg_ms,
               max(u.max_ms) as max_ms
        from usage_daily u join tenants t on t.id = u.tenant_id
        where u.day > :s group by t.id, t.code, t.name order by sum(u.requests) desc limit 50"""),
        {"s": today - timedelta(days=days)}).mappings().all()
    daily = db.execute(text("""
        select day, sum(requests) as requests, sum(errors) as errors from usage_daily
        where day > :s group by day order by day"""), {"s": today - timedelta(days=days)}).mappings().all()
    events = db.execute(text("""
        select e.kind, e.ip, e.detail, e.created_at, t.code as gym_code from security_events e
        left join tenants t on t.id = e.tenant_id order by e.created_at desc limit 60""")).mappings().all()
    kinds = db.execute(text("""
        select kind, count(*) as count from security_events where created_at > now() - interval '7 days'
        group by kind order by count desc""")).mappings().all()
    imps = db.execute(text("""
        select i.admin_email, i.reason, i.created_at, t.code as gym_code from impersonations i
        join tenants t on t.id = i.tenant_id order by i.created_at desc limit 20""")).mappings().all()
    return {
        "uptime": uptime_summary(db, 30),
        "per_gym": [dict(r) for r in per_gym],
        "daily": [{"day": d["day"].isoformat(), "requests": int(d["requests"]), "errors": int(d["errors"])} for d in daily],
        "security_events": [dict(e) for e in events],
        "security_event_counts_7d": [dict(k) for k in kinds],
        "support_access": [dict(i) for i in imps],
    }


# ---------------------------------------------------------------- open a gym as its owner (support)

@router.post("/gyms/{gym_id}/impersonate")
def impersonate(gym_id: str, body: ImpersonateIn, admin=Platform, db=Depends(get_db)):
    """
    A short-lived owner session for support. A reason is required, it is recorded, and the session cannot change
    the owner's password. Time-limited by IMPERSONATION_MINUTES.
    """
    gid = parse_uuid(gym_id)
    owner = db.execute(text("""
        select u.id, u.token_version, t.code, t.active from users u join tenants t on t.id = u.tenant_id
        where u.tenant_id = :t and u.role = 'admin' and u.active order by u.created_at limit 1"""),
        {"t": gid}).mappings().first()
    if owner is None:
        raise HTTPException(404, "This gym has no active owner account")
    if not owner["active"]:
        raise HTTPException(409, "This gym is paused. Reactivate it first.")
    db.execute(text("insert into impersonations (tenant_id, admin_email, reason) values (:t, :e, :r)"),
               {"t": gid, "e": admin.email, "r": body.reason.strip()})
    audit(db, gid, None, "platform.impersonation", gid, {"by": admin.email, "reason": body.reason.strip()})
    security_event(db, "support_access", tenant_id=gid, detail=f"{admin.email}: {body.reason.strip()}"[:300])
    db.commit()
    token = create_token(kind="user", subject=owner["id"], version=owner["token_version"], tenant_id=gid,
                         lifetime=timedelta(minutes=settings.impersonation_minutes),
                         extra={"imp": admin.email})
    return {"access_token": token, "token_type": "bearer", "role": "admin", "gym_code": owner["code"],
            "expires_in_minutes": settings.impersonation_minutes}
