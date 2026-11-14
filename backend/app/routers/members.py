"""Members, staff, coach assignment, account resets, renewal reminders.

Trainers can see every member, their status and renewal reminders, but not payments; changing
accounts, coaches and money stays with the owner.
"""
import base64
import secrets
from datetime import date, timedelta
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, normalise_phone, parse_uuid, require_user, today_for
from ..db import get_db
from ..security import AdminUser, AnyUser, StaffUser, User, hash_secret
from ..services.billing import get_plan, membership_status, record_offline_payment
from ..services.invoice_share import invoice_share
from ..services.leads import mark_joined
from ..services.coaching import autopilot_from_profile, save_member_profile
from ..services.people import create_person, full_phone, masked_phone
from ..services.streaks import Streak, streak_state
from ..services.whatsapp import send_welcome_background

from .coaching import ProfileIn

router = APIRouter(tags=["members"])

Method = Literal["cash", "upi", "card", "bank"]


class OnboardProfileIn(ProfileIn):
    notes: str = Field("", max_length=1000)


class MeasurementIn(BaseModel):
    measured_on: date | None = None
    height_cm: float | None = Field(None, ge=100, le=250)
    weight_kg: float | None = Field(None, ge=25, le=300)
    body_fat_pct: float | None = Field(None, ge=2, le=70)
    chest_cm: float | None = Field(None, ge=40, le=200)
    waist_cm: float | None = Field(None, ge=40, le=200)
    hips_cm: float | None = Field(None, ge=40, le=200)
    arm_cm: float | None = Field(None, ge=10, le=80)
    thigh_cm: float | None = Field(None, ge=20, le=120)
    notes: str = Field("", max_length=500)

    def has_values(self) -> bool:
        return any(v is not None for k, v in self.model_dump().items() if k not in ("measured_on", "notes"))


class PhotoIn(BaseModel):
    data_url: str = Field(..., max_length=700_000)  # a resized JPEG is ~30-80 KB; this allows ~500 KB


class MemberIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., max_length=20)
    pin: str | None = Field(None, max_length=10)
    joined_on: date | None = None
    plan_id: str | None = None
    method: Method | None = None
    amount_inr: int | None = Field(None, ge=0)
    reference: str = Field("", max_length=120)
    offer_id: str | None = None
    whatsapp_opt_in: bool = False
    profile: OnboardProfileIn | None = None
    measurement: MeasurementIn | None = None


class StaffIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., max_length=160)
    password: str = Field(..., min_length=8, max_length=72)
    role: Literal["trainer", "admin"] = "trainer"


class PersonPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=100)
    active: bool | None = None


class CoachIn(BaseModel):
    trainer_id: str | None = None


def _random_pin() -> str:
    while True:
        pin = f"{secrets.randbelow(10**4):04d}"
        if len(set(pin)) > 1 and pin not in "0123456789" and pin not in "9876543210":
            return pin


STATUS_SQL = """
  with cur as (
    select s.user_id, max(s.ends_on) as ends_on
    from subscriptions s
    where s.tenant_id = :t and s.kind = 'membership' and s.status = 'active'
    group by s.user_id
  ),
  last_visit as (
    select user_id, max(session_date) as last_visit from attendance_sessions where tenant_id = :t group by user_id
  )
  select u.id, u.member_code, u.full_name, u.phone_last4, u.active, u.joined_on, u.created_at,
         cur.ends_on, lv.last_visit, tr.full_name as coach_name, ca.trainer_id as coach_id,
         case
           when cur.ends_on is null then 'none'
           when cur.ends_on < :today then 'expired'
           when cur.ends_on < :today + 7 then 'expiring'
           else 'active'
         end as status
  from users u
  left join cur on cur.user_id = u.id
  left join last_visit lv on lv.user_id = u.id
  left join coach_assignments ca on ca.member_id = u.id
  left join users tr on tr.id = ca.trainer_id
  where u.tenant_id = :t and u.role = 'member'
"""


@router.get("/members")
def list_members(
    q: str = Query("", max_length=60),
    status: Literal["all", "active", "expiring", "expired", "none", "inactive"] = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    user: User = StaffUser,
    db=Depends(get_db),
):
    today = today_for(user.timezone)
    where, params = [], {"t": user.tenant_id, "today": today}
    if q.strip():
        where.append("(x.full_name ilike :q or x.member_code ilike :q or x.phone_last4 = :q4)")
        params.update(q=f"%{q.strip()}%", q4=q.strip()[-4:])
    if status == "inactive":
        where.append("not x.active")
    elif status != "all":
        where.append("x.active and x.status = :st")
        params["st"] = status
    clause = ("where " + " and ".join(where)) if where else ""
    base = f"select * from ({STATUS_SQL}) x {clause}"
    total = db.execute(text(f"select count(*) from ({base}) c"), params).scalar()
    rows = db.execute(
        text(f"{base} order by x.full_name limit :lim offset :off"),
        {**params, "lim": page_size, "off": (page - 1) * page_size},
    ).mappings().all()
    counts = db.execute(
        text(f"select status, count(*) from ({STATUS_SQL}) x where x.active group by status"), params
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": {k: v for k, v in counts},
        "items": [{**dict(r), "phone": masked_phone(r["phone_last4"])} for r in rows],
    }


@router.post("/members", status_code=201)
def add_member(body: MemberIn, request: Request, background: BackgroundTasks, user: User = StaffUser, db=Depends(get_db)):
    """
    Sign-up at the gym by the owner or a trainer: details, fitness profile, body measurements and the first
    membership. If no PIN is given, one is generated and shown once to hand to the member.
    """
    phone = normalise_phone(body.phone)
    pin = body.pin or _random_pin()
    person = create_person(db, user.tenant_id, role="member", full_name=body.full_name, phone10=phone,
                           secret=pin, joined_on=body.joined_on, whatsapp_opt_in=body.whatsapp_opt_in)
    result = {**person, "pin": None if body.pin else pin}
    mark_joined(db, user.tenant_id, phone, person["id"], user.id)  # if this number was a lead, it is now Joined
    if body.plan_id:
        if body.method is None:
            raise HTTPException(422, "Choose how the member paid")
        plan = get_plan(db, user.tenant_id, parse_uuid(body.plan_id))
        result["payment"] = record_offline_payment(
            db, tenant_id=user.tenant_id, member_id=person["id"], plan=plan, method=body.method,
            amount_inr=body.amount_inr, reference=body.reference, starts_on=body.joined_on, recorded_by=user.id,
            offer_id=parse_uuid(body.offer_id) if body.offer_id else None,
        )
        # Trainers never see money, so only the owner gets the invoice and its WhatsApp share link.
        if user.role == "admin":
            result["share"] = invoice_share(db, request, user.tenant_id, result["payment"]["invoice"]["id"])
    today = today_for(user.timezone)
    if body.profile:
        save_member_profile(db, user.tenant_id, person["id"], body.profile.model_dump())
    if body.measurement and body.measurement.has_values():
        _add_measurement(db, user, person["id"], body.measurement, today)
    if body.profile:
        result["plan"] = autopilot_from_profile(db, user.tenant_id, person["id"], today)
    gym = db.execute(text("select code, name from tenants where id = :t"), {"t": user.tenant_id}).mappings().first()
    result["gym"] = {"code": gym["code"], "name": gym["name"]}
    audit(db, user.tenant_id, user.id, "member.created", person["member_code"], {"by_role": user.role})
    db.commit()
    background.add_task(send_welcome_background, user.tenant_id, person["id"])
    return result


# ---------------------------------------------------------------- body measurements and photo

def _add_measurement(db, user: User, member_id: str, m: MeasurementIn, today) -> str:
    row = m.model_dump()
    row["measured_on"] = row["measured_on"] or today
    mid = db.execute(text("""
        insert into body_measurements (tenant_id, user_id, measured_on, height_cm, weight_kg, body_fat_pct, chest_cm,
                                       waist_cm, hips_cm, arm_cm, thigh_cm, notes, recorded_by)
        values (:t, :u, :measured_on, :height_cm, :weight_kg, :body_fat_pct, :chest_cm, :waist_cm, :hips_cm, :arm_cm,
                :thigh_cm, :notes, :by) returning id
    """), {**row, "t": user.tenant_id, "u": member_id, "by": user.id}).scalar()
    return str(mid)


@router.get("/members/{member_id}/measurements")
def list_measurements(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    rows = db.execute(text("""
        select b.id, b.measured_on, b.height_cm, b.weight_kg, b.body_fat_pct, b.chest_cm, b.waist_cm, b.hips_cm,
               b.arm_cm, b.thigh_cm, b.notes, s.full_name as recorded_by_name
        from body_measurements b left join users s on s.id = b.recorded_by
        where b.user_id = :u order by b.measured_on desc, b.created_at desc limit 60
    """), {"u": mid}).mappings().all()
    num = ("height_cm", "weight_kg", "body_fat_pct", "chest_cm", "waist_cm", "hips_cm", "arm_cm", "thigh_cm")
    return [{k: (float(v) if k in num and v is not None else v) for k, v in dict(r).items()} for r in rows]


@router.post("/members/{member_id}/measurements", status_code=201)
def add_measurement(member_id: str, body: MeasurementIn, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    if not body.has_values():
        raise HTTPException(422, "Enter at least one measurement")
    new_id = _add_measurement(db, user, mid, body, today_for(user.timezone))
    db.commit()
    return {"id": new_id}


ALLOWED_PHOTOS = {"image/jpeg": b"\xff\xd8\xff", "image/png": b"\x89PNG", "image/webp": b"RIFF"}


@router.put("/members/{member_id}/photo")
def put_photo(member_id: str, body: PhotoIn, user: User = StaffUser, db=Depends(get_db)):
    """A photo taken at the desk, sent as a data URL. Only JPEG, PNG and WebP images up to ~500 KB."""
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    try:
        head, b64 = body.data_url.split(",", 1)
        mime = head.removeprefix("data:").split(";")[0]
        raw = base64.b64decode(b64, validate=True)
    except (ValueError, base64.binascii.Error):
        raise HTTPException(422, "That photo couldn't be read")
    if mime not in ALLOWED_PHOTOS or not raw.startswith(ALLOWED_PHOTOS[mime]) or len(raw) > 512_000:
        raise HTTPException(422, "Use a JPEG, PNG or WebP photo under 500 KB")
    db.execute(text("""
        insert into member_photos (user_id, tenant_id, mime, content, taken_by, updated_at)
        values (:u, :t, :m, :c, :by, now())
        on conflict (user_id) do update set mime = excluded.mime, content = excluded.content,
          taken_by = excluded.taken_by, updated_at = now()
    """), {"u": mid, "t": user.tenant_id, "m": mime, "c": raw, "by": user.id})
    audit(db, user.tenant_id, user.id, "member.photo_updated", mid)
    db.commit()
    return {"ok": True}


@router.get("/members/{member_id}/photo")
def get_photo(member_id: str, user: User = AnyUser, db=Depends(get_db)):
    """Staff of the gym, or the member themselves."""
    mid = parse_uuid(member_id)
    if user.role == "member" and mid != user.id:
        raise HTTPException(404, "No photo")
    row = db.execute(text("select mime, content from member_photos where user_id = :u and tenant_id = :t"),
                     {"u": mid, "t": user.tenant_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "No photo")
    return Response(bytes(row["content"]), media_type=row["mime"],
                    headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.get("/members/{member_id}")
def member_detail(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    row = db.execute(
        text("""
            select u.id, u.member_code, u.full_name, u.phone_enc, u.active, u.joined_on, u.last_login_at, u.consent_at, u.whatsapp_opt_in,
                   ca.trainer_id as coach_id, tr.full_name as coach_name,
                   ms.current_streak, ms.longest_streak, ms.last_qualified_on, ms.start_on, ms.freezes,
                   ms.freeze_progress, ms.recent, ms.keep_by, ms.freeze_from, t.streak_rest_days
            from users u
            join tenants t on t.id = u.tenant_id
            left join coach_assignments ca on ca.member_id = u.id
            left join users tr on tr.id = ca.trainer_id
            left join member_streaks ms on ms.user_id = u.id
            where u.id = :u and u.tenant_id = :t and u.role = 'member'
        """),
        {"u": mid, "t": user.tenant_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Member not found")
    today = today_for(user.timezone)
    subs = db.execute(
        text("""
            select id, plan_name, kind, starts_on, ends_on, price_inr, status from subscriptions
            where user_id = :u order by starts_on desc limit 50
        """),
        {"u": mid},
    ).mappings().all()
    pays = db.execute(
        text("""
            select p.id, p.purpose, p.method, p.status, p.amount_paise, p.description, p.paid_at, p.created_at,
                   i.id as invoice_id, i.number as invoice_number
            from payments p left join invoices i on i.payment_id = p.id
            where p.user_id = :u order by p.created_at desc limit 50
        """),
        {"u": mid},
    ).mappings().all()
    visits = db.execute(
        text("select count(*) from attendance_sessions where user_id = :u and session_date > :d"),
        {"u": mid, "d": today - timedelta(days=30)},
    ).scalar()
    profile = db.execute(text("select * from member_profiles where user_id = :u"), {"u": mid}).mappings().first()
    data = dict(row)
    data["phone"] = full_phone(data.pop("phone_enc"))
    st = streak_state(Streak.from_row(data), today, data.pop("streak_rest_days"))
    for k in ("start_on", "freezes", "freeze_progress", "recent", "keep_by", "freeze_from"):
        data.pop(k)
    data["current_streak"], data["longest_streak"], data["streak"] = st["current"], st["longest"], st
    owner = user.role == "admin"
    return {
        **data,
        "can_manage": owner,
        "status": membership_status(db, mid, today),
        "subscriptions": [dict(s) if owner else {k: v for k, v in dict(s).items() if k != "price_inr"} for s in subs],
        "payments": [dict(p) for p in pays] if owner else [],
        "visits_30d": visits,
        "profile": dict(profile) if profile else None,
        "has_photo": db.execute(text("select exists(select 1 from member_photos where user_id = :u)"), {"u": mid}).scalar(),
    }


@router.patch("/members/{member_id}")
def update_member(member_id: str, body: PersonPatch, user: User = AdminUser, db=Depends(get_db)):
    return _patch_person(member_id, body, user, db, roles=("member",))


@router.post("/members/{member_id}/reset-pin")
def reset_member_pin(member_id: str, user: User = AdminUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    pin = _random_pin()
    db.execute(
        text("update users set secret_hash = :h, token_version = token_version + 1 where id = :u"),
        {"h": hash_secret(pin), "u": mid},
    )
    audit(db, user.tenant_id, user.id, "member.pin_reset", mid)
    db.commit()
    return {"pin": pin}


class EraseIn(BaseModel):
    confirm: Literal[True]


# Personal and health data that goes when a member asks to be erased. Payments, invoices and subscriptions stay,
# because the gym must keep its financial records; they no longer lead to a name (see the erase endpoint below).
ERASE_BY_USER = ("body_measurements", "checkins", "coaching_plans", "contest_preps", "member_photos", "member_profiles",
                 "notifications", "personal_records", "coach_assignments:member_id", "messages:member_id", "pt_logs:client_id", "store_orders:member_id", "facility_visits:member_id", "leads:member_id")


@router.post("/members/{member_id}/erase")
def erase_member(member_id: str, body: EraseIn, user: User = AdminUser, db=Depends(get_db)):
    """
    Right to erasure (DPDP Act s.12 / GDPR Art. 17). Removes the member's profile, body measurements, photo,
    coaching plans, check-ins, messages and notification log, and turns the account into "Former member" with no
    phone, email or working sign-in. Invoices and payment records are kept as financial records and any invoice
    share links stop working. Cannot be undone.
    """
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    for spec in ERASE_BY_USER:  # fixed list above, never user input
        table, _, col = spec.partition(":")
        db.execute(text(f"delete from {table} where {col or 'user_id'} = :u and tenant_id = :t"), {"u": mid, "t": user.tenant_id})
    db.execute(text("update invoices set share_token_version = share_token_version + 1 where user_id = :u"), {"u": mid})
    db.execute(
        text("""
            update users set full_name = 'Former member', email = :e, phone_hash = null, phone_enc = null, phone_last4 = null,
                   secret_hash = :h, active = false, whatsapp_opt_in = false, leaderboard = 'hidden',
                   token_version = token_version + 1
            where id = :u and tenant_id = :t
        """),
        {"e": f"erased-{mid}@erased.invalid", "h": hash_secret(secrets.token_urlsafe(24)), "u": mid, "t": user.tenant_id},
    )
    audit(db, user.tenant_id, user.id, "member.erased", mid)
    db.commit()
    return {"ok": True}


@router.put("/members/{member_id}/coach")
def set_coach(member_id: str, body: CoachIn, user: User = AdminUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    if body.trainer_id is None:
        db.execute(text("delete from coach_assignments where member_id = :m"), {"m": mid})
    else:
        tid = parse_uuid(body.trainer_id)
        trainer = require_user(db, user.tenant_id, tid)
        if trainer["role"] not in ("trainer", "admin"):
            raise HTTPException(400, "Coaches must be trainers or owners")
        db.execute(
            text("""
                insert into coach_assignments (member_id, tenant_id, trainer_id) values (:m, :t, :tr)
                on conflict (member_id) do update set trainer_id = excluded.trainer_id, created_at = now()
            """),
            {"m": mid, "t": user.tenant_id, "tr": tid},
        )
    audit(db, user.tenant_id, user.id, "member.coach_set", mid, {"trainer_id": body.trainer_id})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- staff

@router.get("/staff")
def list_staff(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select u.id, u.full_name, u.email, u.role, u.active, u.last_login_at,
              (select count(*) from coach_assignments ca where ca.trainer_id = u.id) as clients,
              exists(select 1 from trainer_shifts s where s.trainer_id = u.id and s.clock_out is null) as on_shift
            from users u where u.tenant_id = :t and u.role in ('admin', 'trainer')
            order by u.role, u.full_name
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/staff", status_code=201)
def add_staff(body: StaffIn, user: User = AdminUser, db=Depends(get_db)):
    person = create_person(db, user.tenant_id, role=body.role, full_name=body.full_name,
                           email=body.email, secret=body.password)
    audit(db, user.tenant_id, user.id, "staff.created", person["id"], {"role": body.role})
    db.commit()
    return person


@router.patch("/staff/{staff_id}")
def update_staff(staff_id: str, body: PersonPatch, user: User = AdminUser, db=Depends(get_db)):
    if parse_uuid(staff_id) == user.id and body.active is False:
        raise HTTPException(400, "You can't deactivate your own account")
    return _patch_person(staff_id, body, user, db, roles=("trainer", "admin"))


@router.post("/staff/{staff_id}/reset-password")
def reset_staff_password(staff_id: str, user: User = AdminUser, db=Depends(get_db)):
    sid = parse_uuid(staff_id)
    person = require_user(db, user.tenant_id, sid)
    if person["role"] == "member":
        raise HTTPException(400, "Use PIN reset for members")
    temp = secrets.token_urlsafe(9)
    db.execute(
        text("update users set secret_hash = :h, token_version = token_version + 1 where id = :u"),
        {"h": hash_secret(temp), "u": sid},
    )
    audit(db, user.tenant_id, user.id, "staff.password_reset", sid)
    db.commit()
    return {"password": temp}


def _patch_person(person_id: str, body: PersonPatch, user: User, db, roles: tuple):
    pid = parse_uuid(person_id)
    person = require_user(db, user.tenant_id, pid)
    if person["role"] not in roles:
        raise HTTPException(404, "Not found")
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(400, "Nothing to update")
    if "full_name" in changes:
        db.execute(text("update users set full_name = :n where id = :u"), {"n": changes["full_name"].strip(), "u": pid})
    if "active" in changes:
        # Deactivating signs the person out everywhere straight away.
        db.execute(
            text("update users set active = :a, token_version = token_version + 1 where id = :u"),
            {"a": changes["active"], "u": pid},
        )
    audit(db, user.tenant_id, user.id, "person.updated", pid, changes)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- renewal reminders

def _wa_link(phone10: str | None, message: str) -> str | None:
    return f"https://wa.me/91{phone10}?text={quote(message)}" if phone10 else None


@router.get("/reminders/renewals")
def renewal_reminders(
    window_days: int = Query(7, ge=1, le=60),
    lapsed_days: int = Query(30, ge=0, le=180),
    user: User = StaffUser,
    db=Depends(get_db),
):
    """Members whose membership ends soon or ended recently, each with a ready WhatsApp message."""
    today = today_for(user.timezone)
    rows = db.execute(
        text(f"""
            select * from ({STATUS_SQL}) x
            where x.active and x.ends_on between :lo and :hi
            order by x.ends_on
        """),
        {"t": user.tenant_id, "today": today, "lo": today - timedelta(days=lapsed_days), "hi": today + timedelta(days=window_days)},
    ).mappings().all()
    enc = dict(db.execute(
        text("select id, phone_enc from users where tenant_id = :t and role = 'member'"), {"t": user.tenant_id}
    ).all())
    out = []
    for r in rows:
        first = r["full_name"].split()[0]
        days = (r["ends_on"] - today).days
        if days >= 0:
            when = "today" if days == 0 else ("tomorrow" if days == 1 else f"on {r['ends_on']:%d %b}")
            msg = (f"Hi {first}, your {user.tenant_name} membership ends {when}. "
                   f"Renew at the front desk or in the Veltrix app to keep your streak going. See you at the gym!")
        else:
            msg = (f"Hi {first}, we miss you at {user.tenant_name}! Your membership ended on {r['ends_on']:%d %b}. "
                   f"Come back this week and we'll help you pick up where you left off.")
        out.append({
            "id": r["id"], "member_code": r["member_code"], "full_name": r["full_name"],
            "ends_on": r["ends_on"], "days_left": days, "last_visit": r["last_visit"],
            "message": msg, "whatsapp_url": _wa_link(full_phone(enc.get(r["id"])), msg),
        })
    return out
