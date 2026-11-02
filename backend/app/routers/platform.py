"""Veltrix's own console: onboard gyms, pause them, see how each one is doing."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import audit, parse_uuid
from ..db import get_db
from ..security import current_platform_admin
from ..services.people import create_person
from ..services.gamification import add_default_rewards
from ..themes import clean_theme

router = APIRouter(prefix="/platform", tags=["platform"])
Platform = Depends(current_platform_admin)

# Starter packages for a new gym: (name, kind, months, price, sort, bonus_months, benefits). The owner edits them.
DEFAULT_PLANS = [
    ("Monthly", "membership", 1, 1500, 1, 0, []),
    ("Quarterly", "membership", 3, 4000, 2, 0, []),
    ("Half-yearly", "membership", 6, 7500, 3, 0, ["1 free diet consultation"]),
    ("Annual", "membership", 12, 13000, 4, 1, ["1 month free", "2 guest passes"]),
    ("PT: 12 sessions / month", "pt", 1, 6000, 5, 0, ["12 one-to-one sessions"]),
]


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
    theme: str = Field("veltrix", max_length=20)
    theme_a: str | None = Field(None, max_length=7)
    theme_b: str | None = Field(None, max_length=7)


class GymPatch(BaseModel):
    active: bool | None = None
    platform_plan: str | None = Field(None, max_length=40)
    platform_notes: str | None = Field(None, max_length=2000)
    tier: str | None = Field(None, pattern="^(free|pro)$")
    pro_until: date | None = None
    clear_pro_until: bool = False
    theme: str | None = Field(None, max_length=20)
    theme_a: str | None = Field(None, max_length=7)
    theme_b: str | None = Field(None, max_length=7)


@router.get("/gyms")
def list_gyms(admin=Platform, db=Depends(get_db)):
    rows = db.execute(text("""
        select t.id, t.code, t.name, t.active, t.platform_plan, t.tier, t.pro_until, t.platform_notes, t.created_at,
          t.theme, t.theme_a, t.theme_b,
          (select count(*) from users u where u.tenant_id = t.id and u.role = 'member' and u.active) as members,
          (select count(distinct s.user_id) from subscriptions s
             where s.tenant_id = t.id and s.kind = 'membership' and s.status = 'active'
               and (now() at time zone t.timezone)::date between s.starts_on and s.ends_on) as active_members,
          (select count(*) from users u where u.tenant_id = t.id and u.role = 'trainer' and u.active) as trainers,
          (select coalesce(sum(p.amount_paise), 0) from payments p
             where p.tenant_id = t.id and p.status = 'paid' and p.paid_at >= date_trunc('month', now())) as revenue_month_paise,
          (select max(u.last_login_at) from users u where u.tenant_id = t.id) as last_activity
        from tenants t order by t.created_at desc
    """)).mappings().all()
    return [dict(r) for r in rows]


@router.post("/gyms", status_code=201)
def create_gym(body: GymIn, admin=Platform, db=Depends(get_db)):
    look = clean_theme(body.theme, body.theme_a, body.theme_b)
    try:
        with db.begin_nested():
            tenant_id = db.execute(
                text("""insert into tenants (code, name, phone, address, platform_plan, tier, pro_until, theme, theme_a, theme_b)
                        values (:c, :n, :p, :a, :pp, :tier, :pu, :theme, :theme_a, :theme_b) returning id"""),
                {"c": body.code, "n": body.name.strip(), "p": body.phone, "a": body.address, "pp": body.platform_plan,
                 "tier": body.tier, **look,
                 "pu": date.today() + timedelta(days=body.pro_days) if body.tier == "pro" and body.pro_days else None},
            ).scalar()
    except IntegrityError:
        raise HTTPException(409, "That gym code is taken. Pick another.")
    tenant_id = str(tenant_id)
    owner = create_person(db, tenant_id, role="admin", full_name=body.owner_name, email=body.owner_email,
                          secret=body.owner_password)
    for name, kind, months, price, sort, bonus, benefits in DEFAULT_PLANS:
        db.execute(
            text("""insert into membership_plans (tenant_id, name, kind, duration_days, duration_months, price_inr, sort,
                                                  bonus_months, benefits)
                    values (:t, :n, :k, :d, :m, :p, :s, :b, :bf)"""),
            {"t": tenant_id, "n": name, "k": kind, "d": months * 30, "m": months, "p": price, "s": sort, "b": bonus, "bf": benefits},
        )
    add_default_rewards(db, tenant_id)
    audit(db, tenant_id, None, "platform.gym_created", body.code, {"by": admin.email})
    db.commit()
    return {"id": tenant_id, "code": body.code, "owner_id": owner["id"]}


@router.patch("/gyms/{gym_id}")
def update_gym(gym_id: str, body: GymPatch, admin=Platform, db=Depends(get_db)):
    gid = parse_uuid(gym_id)
    changes = body.model_dump(exclude_none=True)
    if changes.pop("clear_pro_until", False):
        changes["pro_until"] = None
    a, b = changes.pop("theme_a", None), changes.pop("theme_b", None)
    if "theme" in changes:
        changes.update(clean_theme(changes.pop("theme"), a, b))
    if not changes:
        raise HTTPException(400, "Nothing to update")
    sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys come from the model, not the request
    found = db.execute(text(f"update tenants set {sets} where id = :id returning id"), {**changes, "id": gid}).first()
    if found is None:
        raise HTTPException(404, "Gym not found")
    audit(db, gid, None, "platform.gym_updated", gid, {"by": admin.email, **changes})
    db.commit()
    return {"ok": True}
