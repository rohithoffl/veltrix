"""
Leads: people who enquired but have not joined yet.

Staff (owner and trainers) add leads, log calls and messages, set the next follow-up and move leads through the
stages. Joining happens by adding the person as a member: that marks the lead Joined on its own (see
services/leads.mark_joined). Only the owner can delete a lead or see the conversion numbers.

The public enquiry form sits in `public_router`: no sign-in, one gym per link, rate limited, and it never reveals
whether a number is already known.
"""
from datetime import date, timedelta
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import audit, normalise_phone, parse_uuid, today_for
from ..crypto import decrypt_phone, encrypt_phone, phone_hash
from ..db import get_db
from ..security import AdminUser, StaffUser, User, client_ip
from ..services.leads import (
    INTERESTS, LOST_REASONS, OPEN_STAGES, PUBLIC_PER_GYM_PER_HOUR, PUBLIC_PER_IP_PER_HOUR, PUBLIC_SOURCES, SOURCES,
    STAGE_LABEL, STAGES, add_event, create_lead, find_lead_by_phone, find_member_by_phone, reenquiry,
)
from ..themes import theme_out
from ..tiers import has_feature
from .branding import logo_version

router = APIRouter(prefix="/gym/leads", tags=["leads"])
public_router = APIRouter(prefix="/auth/gym", tags=["leads-public"])

Source = Literal["walk_in", "phone_call", "instagram", "facebook", "google", "whatsapp", "poster", "referral",
                 "website", "enquiry_form", "other"]
Reason = Literal["price", "location", "timing", "not_interested", "no_response", "other"]


# ---------------------------------------------------------------- input models

class LeadIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., max_length=20)
    source: Source = "walk_in"
    interest: str = Field("", max_length=80)
    notes: str = Field("", max_length=1000)
    next_follow_up: date | None = None
    assigned_to: str | None = None


class LeadPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=100)
    phone: str | None = Field(None, max_length=20)
    source: Source | None = None
    interest: str | None = Field(None, max_length=80)
    notes: str | None = Field(None, max_length=1000)
    next_follow_up: date | None = None      # sent as null = clear it
    assigned_to: str | None = None          # sent as null = unassigned


class LogIn(BaseModel):
    kind: Literal["call", "whatsapp", "visit", "note"]
    note: str = Field("", max_length=500)
    next_follow_up: date | None = None      # sent as null = no follow-up needed


class StageIn(BaseModel):
    stage: str = Field(..., max_length=20)
    lost_reason: Reason | None = None
    note: str = Field("", max_length=300)


class PhoneCheckIn(BaseModel):
    phone: str = Field(..., max_length=20)


# ---------------------------------------------------------------- helpers

def _first(name: str) -> str:
    return (name or "").split()[0] if (name or "").strip() else "there"


def _wa_link(phone10: str | None, message: str) -> str | None:
    return f"https://wa.me/91{phone10}?text={quote(message)}" if phone10 else None


def _message(user: User, name: str) -> str:
    return (f"Hi {_first(name)}, this is {user.tenant_name}. Thanks for your interest in joining us! "
            f"Would you like to drop by for a quick tour? Let us know a time that suits you.")


def _staff_id(db, tenant_id: str, staff_id: str | None) -> str | None:
    """An assignee must be an active owner or trainer of this gym."""
    if staff_id is None:
        return None
    sid = parse_uuid(staff_id)
    ok = db.execute(
        text("select 1 from users where id = :u and tenant_id = :t and role in ('admin', 'trainer') and active"),
        {"u": sid, "t": tenant_id},
    ).first()
    if ok is None:
        raise HTTPException(404, "That team member was not found")
    return sid


def _lead_row(db, tenant_id: str, lead_id: str):
    row = db.execute(
        text("""
            select l.*, a.full_name as assigned_name, c.full_name as created_name,
                   m.full_name as member_name, m.member_code
            from leads l
            left join users a on a.id = l.assigned_to
            left join users c on c.id = l.created_by
            left join users m on m.id = l.member_id
            where l.id = :l and l.tenant_id = :t
        """),
        {"l": lead_id, "t": tenant_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Lead not found")
    return row


def _item(r, today: date) -> dict:
    nf = r["next_follow_up"]
    return {
        "id": str(r["id"]), "full_name": r["full_name"], "phone": f"••••• •{r['phone_last4']}", "source": r["source"],
        "interest": r["interest"], "notes": r["notes"], "stage": r["stage"], "stage_label": STAGE_LABEL[r["stage"]],
        "lost_reason": r["lost_reason"], "next_follow_up": nf.isoformat() if nf else None,
        "overdue": bool(nf and nf < today and r["stage"] in OPEN_STAGES),
        "due_today": bool(nf and nf == today and r["stage"] in OPEN_STAGES),
        "assigned_to": str(r["assigned_to"]) if r["assigned_to"] else None, "assigned_name": r["assigned_name"] or "",
        "created_at": r["created_at"].isoformat(), "last_contact_at": r["last_contact_at"].isoformat() if r["last_contact_at"] else None,
        "from_form": r["consent_at"] is not None,
    }


LIST_SQL = """
    select l.id, l.full_name, l.phone_last4, l.source, l.interest, l.notes, l.stage, l.lost_reason, l.next_follow_up,
           l.assigned_to, l.consent_at, l.created_at, l.last_contact_at, a.full_name as assigned_name
    from leads l left join users a on a.id = l.assigned_to
    where l.tenant_id = :t
"""


# ---------------------------------------------------------------- staff: reading

@router.get("/meta")
def meta(user: User = StaffUser, db=Depends(get_db)):
    staff = db.execute(
        text("select id, full_name, role from users where tenant_id = :t and role in ('admin', 'trainer') and active order by role, full_name"),
        {"t": user.tenant_id},
    ).mappings().all()
    return {
        "stages": [{"key": k, "label": STAGE_LABEL[k]} for k in STAGES],
        "open_stages": list(OPEN_STAGES),
        "sources": list(SOURCES),
        "lost_reasons": list(LOST_REASONS),
        "interests": list(INTERESTS),
        "staff": [{"id": str(s["id"]), "full_name": s["full_name"], "role": s["role"]} for s in staff],
    }


@router.get("/summary")
def summary(user: User = StaffUser, db=Depends(get_db)):
    """Numbers for the menu badge and the top of the Leads page."""
    today = today_for(user.timezone)
    row = db.execute(
        text("""
            select count(*) filter (where stage in ('new', 'contacted', 'trial_booked', 'trial_done')) as open,
                   count(*) filter (where stage = 'new') as new,
                   count(*) filter (where stage in ('new', 'contacted', 'trial_booked', 'trial_done') and next_follow_up = :d) as due_today,
                   count(*) filter (where stage in ('new', 'contacted', 'trial_booked', 'trial_done') and next_follow_up < :d) as overdue
            from leads where tenant_id = :t
        """),
        {"t": user.tenant_id, "d": today},
    ).mappings().first()
    return dict(row)


@router.get("")
def list_leads(
    stage: str = Query("open", max_length=20),
    q: str = Query("", max_length=60),
    source: str = Query("", max_length=20),
    due: Literal["", "today", "overdue", "week"] = "",
    mine: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    user: User = StaffUser,
    db=Depends(get_db),
):
    if stage not in ("open", "all") and stage not in STAGES:
        raise HTTPException(422, "Unknown stage")
    if source and source not in SOURCES:
        raise HTTPException(422, "Unknown source")
    today = today_for(user.timezone)
    where, params = [], {"t": user.tenant_id, "d": today}
    if stage == "open":
        where.append("l.stage in ('new', 'contacted', 'trial_booked', 'trial_done')")
    elif stage != "all":
        where.append("l.stage = :st")
        params["st"] = stage
    if source:
        where.append("l.source = :src")
        params["src"] = source
    if mine:
        where.append("l.assigned_to = :me")
        params["me"] = user.id
    if due == "today":
        where.append("l.next_follow_up = :d and l.stage in ('new', 'contacted', 'trial_booked', 'trial_done')")
    elif due == "overdue":
        where.append("l.next_follow_up < :d and l.stage in ('new', 'contacted', 'trial_booked', 'trial_done')")
    elif due == "week":
        where.append("l.next_follow_up between :d and :wk and l.stage in ('new', 'contacted', 'trial_booked', 'trial_done')")
        params["wk"] = today + timedelta(days=7)
    term = q.strip()
    if term:
        digits = "".join(c for c in term if c.isdigit())
        clauses = ["l.full_name ilike :q"]
        params["q"] = f"%{term}%"
        if len(digits) >= 4:
            clauses.append("l.phone_last4 = :q4")
            params["q4"] = digits[-4:]
        if len(digits) >= 10:
            try:
                clauses.append("l.phone_hash = :qh")
                params["qh"] = phone_hash(user.tenant_id, normalise_phone(digits))
            except HTTPException:
                pass
        where.append("(" + " or ".join(clauses) + ")")
    clause = (" and " + " and ".join(where)) if where else ""
    total = db.execute(text(f"select count(*) from leads l where l.tenant_id = :t{clause}"), params).scalar()
    rows = db.execute(
        text(f"""{LIST_SQL}{clause}
                 order by (l.next_follow_up is null), l.next_follow_up, l.created_at desc limit :lim offset :off"""),
        {**params, "lim": page_size, "off": (page - 1) * page_size},
    ).mappings().all()
    counts = db.execute(text("select stage, count(*) from leads where tenant_id = :t group by stage"), {"t": user.tenant_id}).all()
    return {"total": total, "page": page, "page_size": page_size, "counts": {k: v for k, v in counts},
            "items": [_item(r, today) for r in rows]}


@router.get("/today")
def follow_ups_today(user: User = StaffUser, db=Depends(get_db)):
    """Everyone due for a call today or overdue, each with a tap-to-call number and a ready WhatsApp message."""
    today = today_for(user.timezone)
    rows = db.execute(
        text(f"""{LIST_SQL} and l.stage in ('new', 'contacted', 'trial_booked', 'trial_done') and l.next_follow_up <= :d
                 order by l.next_follow_up, l.created_at limit 100"""),
        {"t": user.tenant_id, "d": today},
    ).mappings().all()
    enc = dict(db.execute(
        text("select id, phone_enc from leads where id = any(cast(:ids as uuid[])) and tenant_id = :t"),
        {"ids": [str(r["id"]) for r in rows], "t": user.tenant_id},
    ).all()) if rows else {}
    out = []
    for r in rows:
        phone = decrypt_phone(enc.get(r["id"]))
        msg = _message(user, r["full_name"])
        out.append({**_item(r, today), "tel": f"tel:+91{phone}" if phone else None, "whatsapp_url": _wa_link(phone, msg)})
    return out


@router.post("/check")
def check_phone(body: PhoneCheckIn, user: User = StaffUser, db=Depends(get_db)):
    """Before adding: is this number already a lead, or already a member?"""
    phone = normalise_phone(body.phone)
    lead = find_lead_by_phone(db, user.tenant_id, phone)
    member = find_member_by_phone(db, user.tenant_id, phone)
    return {
        "lead": {"id": str(lead["id"]), "full_name": lead["full_name"], "stage": lead["stage"],
                 "stage_label": STAGE_LABEL[lead["stage"]]} if lead else None,
        "member": {"id": str(member["id"]), "full_name": member["full_name"], "member_code": member["member_code"]} if member else None,
    }


@router.get("/stats")
def stats(days: int = Query(30, ge=7, le=365), user: User = AdminUser, db=Depends(get_db)):
    """The owner's numbers: how many enquiries, how many joined, which source works, why leads are lost."""
    today = today_for(user.timezone)
    start = today - timedelta(days=days - 1)
    p = {"t": user.tenant_id, "s": start, "tz": user.timezone}
    cohort = "tenant_id = :t and (created_at at time zone :tz)::date >= :s"
    total = db.execute(
        text(f"""select count(*) as leads, count(*) filter (where stage = 'joined') as joined,
                        avg(extract(epoch from (converted_at - created_at)) / 86400) filter (where stage = 'joined') as avg_days
                 from leads where {cohort}"""), p,
    ).mappings().first()
    by_source = db.execute(
        text(f"""select source, count(*) as leads, count(*) filter (where stage = 'joined') as joined
                 from leads where {cohort} group by source order by count(*) desc"""), p,
    ).mappings().all()
    by_stage = db.execute(text(f"select stage, count(*) from leads where {cohort} group by stage"), p).all()
    reasons = db.execute(
        text(f"""select lost_reason, count(*) from leads where {cohort} and stage = 'lost' and lost_reason is not null
                 group by lost_reason order by count(*) desc"""), p,
    ).all()
    open_now = db.execute(
        text("select count(*) from leads where tenant_id = :t and stage in ('new', 'contacted', 'trial_booked', 'trial_done')"),
        {"t": user.tenant_id},
    ).scalar()
    def pct(j: int, n: int) -> float:
        return round(100 * j / n, 1) if n else 0.0

    return {
        "days": days, "since": start.isoformat(), "leads": total["leads"], "joined": total["joined"],
        "conversion_pct": pct(total["joined"], total["leads"]),
        "avg_days_to_join": round(float(total["avg_days"]), 1) if total["avg_days"] is not None else None,
        "open_now": open_now,
        "by_stage": {k: v for k, v in by_stage},
        "by_source": [{"source": r["source"], "leads": r["leads"], "joined": r["joined"], "pct": pct(r["joined"], r["leads"])} for r in by_source],
        "lost_reasons": [{"reason": k, "count": v} for k, v in reasons],
    }


@router.get("/{lead_id}")
def lead_detail(lead_id: str, user: User = StaffUser, db=Depends(get_db)):
    lid = parse_uuid(lead_id)
    r = _lead_row(db, user.tenant_id, lid)
    today = today_for(user.timezone)
    phone = decrypt_phone(r["phone_enc"])
    events = db.execute(
        text("""
            select e.id, e.kind, e.body, e.from_stage, e.to_stage, e.created_at, u.full_name as actor
            from lead_events e left join users u on u.id = e.actor_id
            where e.lead_id = :l and e.tenant_id = :t order by e.created_at desc limit 100
        """),
        {"l": lid, "t": user.tenant_id},
    ).mappings().all()
    base = _item({**dict(r), "assigned_name": r["assigned_name"]}, today)
    return {
        **base,
        "phone": phone,
        "phone_masked": base["phone"],
        "tel": f"tel:+91{phone}" if phone else None,
        "whatsapp_url": _wa_link(phone, _message(user, r["full_name"])),
        "created_by_name": r["created_name"] or "",
        "consented": r["consent_at"] is not None,
        "converted_at": r["converted_at"].isoformat() if r["converted_at"] else None,
        "member": {"id": str(r["member_id"]), "full_name": r["member_name"], "member_code": r["member_code"]} if r["member_id"] else None,
        "events": [{"id": str(e["id"]), "kind": e["kind"], "body": e["body"], "from_stage": e["from_stage"],
                    "to_stage": e["to_stage"], "created_at": e["created_at"].isoformat(), "actor": e["actor"] or ""} for e in events],
    }


# ---------------------------------------------------------------- staff: writing

@router.post("", status_code=201)
def add_lead(body: LeadIn, user: User = StaffUser, db=Depends(get_db)):
    phone = normalise_phone(body.phone)
    member = find_member_by_phone(db, user.tenant_id, phone)
    if member is not None:
        raise HTTPException(409, f"That number already belongs to member {member['member_code']} ({member['full_name']}).")
    today = today_for(user.timezone)
    if body.next_follow_up and body.next_follow_up < today:
        raise HTTPException(422, "Pick today or a later date for the follow-up")
    assignee = _staff_id(db, user.tenant_id, body.assigned_to) if body.assigned_to else user.id
    lead_id = create_lead(
        db, user.tenant_id, full_name=body.full_name, phone10=phone, source=body.source, interest=body.interest,
        notes=body.notes, next_follow_up=body.next_follow_up or today, assigned_to=assignee, created_by=user.id,
    )
    audit(db, user.tenant_id, user.id, "lead.created", lead_id, {"source": body.source})
    db.commit()
    return {"id": lead_id}


@router.patch("/{lead_id}")
def update_lead(lead_id: str, body: LeadPatch, user: User = StaffUser, db=Depends(get_db)):
    lid = parse_uuid(lead_id)
    _lead_row(db, user.tenant_id, lid)
    sent = body.model_fields_set
    sets, params = [], {"l": lid, "t": user.tenant_id}
    for field in ("full_name", "source", "interest", "notes"):
        if field in sent and getattr(body, field) is not None:
            value = getattr(body, field)
            sets.append(f"{field} = :{field}")
            params[field] = value.strip() if isinstance(value, str) else value
    if "next_follow_up" in sent:
        if body.next_follow_up and body.next_follow_up < today_for(user.timezone):
            raise HTTPException(422, "Pick today or a later date for the follow-up")
        sets.append("next_follow_up = :nf")
        params["nf"] = body.next_follow_up
    if "assigned_to" in sent:
        sets.append("assigned_to = :a")
        params["a"] = _staff_id(db, user.tenant_id, body.assigned_to)
    if "phone" in sent and body.phone is not None:
        phone = normalise_phone(body.phone)
        member = find_member_by_phone(db, user.tenant_id, phone)
        if member is not None:
            raise HTTPException(409, f"That number already belongs to member {member['member_code']} ({member['full_name']}).")
        sets += ["phone_hash = :ph", "phone_enc = :pe", "phone_last4 = :p4"]
        params.update(ph=phone_hash(user.tenant_id, phone), pe=encrypt_phone(phone), p4=phone[-4:])
        try:
            with db.begin_nested():
                db.execute(text(f"update leads set {', '.join(sets)}, updated_at = now() where id = :l and tenant_id = :t"), params)
        except IntegrityError:
            raise HTTPException(409, "Another lead already has that number")
    elif sets:
        db.execute(text(f"update leads set {', '.join(sets)}, updated_at = now() where id = :l and tenant_id = :t"), params)
    audit(db, user.tenant_id, user.id, "lead.updated", lid, {"fields": sorted(sent)})
    db.commit()
    return {"ok": True}


@router.post("/{lead_id}/log", status_code=201)
def log_activity(lead_id: str, body: LogIn, user: User = StaffUser, db=Depends(get_db)):
    """A call, a WhatsApp message, a visit to the gym or a note. Optionally sets the next follow-up date in the same step."""
    lid = parse_uuid(lead_id)
    lead = _lead_row(db, user.tenant_id, lid)
    if body.kind == "note" and not body.note.strip():
        raise HTTPException(422, "Write the note first")
    sent = body.model_fields_set
    if "next_follow_up" in sent and body.next_follow_up and body.next_follow_up < today_for(user.timezone):
        raise HTTPException(422, "Pick today or a later date for the follow-up")
    add_event(db, user.tenant_id, lid, body.kind, body.note, user.id)
    sets = ["updated_at = now()"]
    params = {"l": lid, "t": user.tenant_id}
    if body.kind != "note":
        sets.append("last_contact_at = now()")
    if body.kind in ("call", "whatsapp") and lead["stage"] == "new":
        sets.append("stage = 'contacted'")
        add_event(db, user.tenant_id, lid, "stage", "", user.id, "new", "contacted")
    if "next_follow_up" in sent:
        sets.append("next_follow_up = :nf")
        params["nf"] = body.next_follow_up
    db.execute(text(f"update leads set {', '.join(sets)} where id = :l and tenant_id = :t"), params)
    db.commit()
    return {"ok": True}


@router.post("/{lead_id}/stage")
def set_stage(lead_id: str, body: StageIn, user: User = StaffUser, db=Depends(get_db)):
    lid = parse_uuid(lead_id)
    lead = _lead_row(db, user.tenant_id, lid)
    if body.stage == "joined":
        raise HTTPException(422, "A lead becomes Joined when you add them as a member. Use 'Add as member' on the lead.")
    if body.stage not in OPEN_STAGES and body.stage != "lost":
        raise HTTPException(422, "Unknown stage")
    if lead["stage"] == "joined":
        raise HTTPException(409, "This person is already a member")
    if body.stage == "lost" and body.lost_reason is None:
        raise HTTPException(422, "Choose why they didn't join")
    if body.stage == lead["stage"]:
        return {"ok": True}
    if body.stage == "lost":
        db.execute(
            text("update leads set stage = 'lost', lost_reason = :r, next_follow_up = null, updated_at = now() where id = :l and tenant_id = :t"),
            {"r": body.lost_reason, "l": lid, "t": user.tenant_id},
        )
        note = f"{body.lost_reason.replace('_', ' ')}. {body.note}".strip()
    else:
        db.execute(
            text("update leads set stage = :s, lost_reason = null, updated_at = now() where id = :l and tenant_id = :t"),
            {"s": body.stage, "l": lid, "t": user.tenant_id},
        )
        note = body.note
    add_event(db, user.tenant_id, lid, "stage", note, user.id, lead["stage"], body.stage)
    db.commit()
    return {"ok": True}


@router.delete("/{lead_id}")
def delete_lead(lead_id: str, user: User = AdminUser, db=Depends(get_db)):
    lid = parse_uuid(lead_id)
    lead = _lead_row(db, user.tenant_id, lid)
    db.execute(text("delete from leads where id = :l and tenant_id = :t"), {"l": lid, "t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "lead.deleted", lid, {"stage": lead["stage"]})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- public enquiry form

class EnquiryIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., max_length=20)
    interest: str = Field("", max_length=80)
    message: str = Field("", max_length=300)
    consent: bool = False
    src: str = Field("", max_length=20)
    website: str = Field("", max_length=200)   # hidden field: people leave it empty, bots fill it in


def _form_tenant(db, code: str):
    t = db.execute(
        text("select id, code, name, active, theme, theme_a, theme_b from tenants where code = :c"),
        {"c": (code or "").strip().lower()},
    ).mappings().first()
    if t is None or not t["active"] or not has_feature(db, str(t["id"]), "leads"):
        raise HTTPException(404, "This enquiry form isn't available")
    return t


@public_router.get("/{code}/enquiry")
def enquiry_form(code: str, db=Depends(get_db)):
    """Public: what the enquiry page needs to show: the gym's name and look, and the choices."""
    t = _form_tenant(db, code)
    return {"code": t["code"], "name": t["name"], "theme": theme_out(t), "logo_v": logo_version(db, str(t["id"])),
            "interests": list(INTERESTS)}


@public_router.post("/{code}/enquiry", status_code=201)
def submit_enquiry(code: str, body: EnquiryIn, request: Request, db=Depends(get_db)):
    """
    Public: someone fills the gym's form. They always get the same answer, whether or not their number is already
    known, so the form cannot be used to find out who is a lead or a member.
    """
    t = _form_tenant(db, code)
    tid = str(t["id"])
    done = {"ok": True, "message": f"Thanks! {t['name']} will get in touch with you soon."}
    if body.website.strip():
        return done  # a bot: pretend it worked, store nothing
    if not body.consent:
        raise HTTPException(422, "Please tick the box so the gym can contact you")
    phone = normalise_phone(body.phone)

    ip = client_ip(request)
    ip_key, gym_key = f"enquiry|{ip}", f"enquiry-gym|{tid}"
    counts = dict(db.execute(
        text("""select key, count(*) from login_attempts where key in (:a, :b) and created_at > now() - interval '1 hour' group by key"""),
        {"a": ip_key, "b": gym_key},
    ).all())
    if counts.get(ip_key, 0) >= PUBLIC_PER_IP_PER_HOUR or counts.get(gym_key, 0) >= PUBLIC_PER_GYM_PER_HOUR:
        raise HTTPException(429, "Too many enquiries just now. Please try again in a little while.")
    for key in (ip_key, gym_key):
        db.execute(text("insert into login_attempts (key, ip, success) values (:k, :ip, true)"), {"k": key, "ip": ip})

    today = today_for(_tenant_tz(db, tid))
    interest = body.interest.strip() if body.interest.strip() in INTERESTS else ""
    message = body.message.strip()
    if find_member_by_phone(db, tid, phone) is None:
        lead = find_lead_by_phone(db, tid, phone)
        if lead is None:
            source = body.src if body.src in PUBLIC_SOURCES else "enquiry_form"
            try:
                create_lead(db, tid, full_name=body.name, phone10=phone, source=source, interest=interest,
                            notes=message, next_follow_up=today, assigned_to=None, created_by=None, consent=True)
            except HTTPException:  # two submissions at the same moment: the first one won
                lead = find_lead_by_phone(db, tid, phone)
        if lead is not None:
            reenquiry(db, tid, lead, today, message)
    db.commit()
    return done


def _tenant_tz(db, tenant_id: str) -> str:
    return db.execute(text("select timezone from tenants where id = :t"), {"t": tenant_id}).scalar() or "Asia/Kolkata"
