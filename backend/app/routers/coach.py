"""Coach side: today view, client record, plan review and editing, replies, PT logs, contest prep."""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from .. import plan_engine
from ..common import parse_uuid, today_for
from ..db import get_db
from ..tiers import require_feature
from ..security import StaffUser, User
from ..services.billing import membership_status
from ..services.coaching import (
    DIVISIONS, coach_scope_sql, create_plan, draft_contest_schedule, ensure_client, load_profile, send_plan,
    system_message,
)

router = APIRouter(prefix="/coach", tags=["coach"])


# ---------------------------------------------------------------- plan payload (coach edits)

class ExerciseIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    muscle: str = Field("", max_length=40)
    equipment: str = Field("", max_length=40)
    sets: int = Field(..., ge=1, le=10)
    reps: str = Field(..., min_length=1, max_length=20)


class DayIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=80)
    exercises: list[ExerciseIn] = Field(..., max_length=15)


class TrainingIn(BaseModel):
    split_name: str = Field(..., max_length=60)
    note: str = Field("", max_length=1000)
    days: list[DayIn] = Field(..., min_length=1, max_length=7)


class TargetsIn(BaseModel):
    calories: int = Field(..., ge=800, le=6000)
    protein_g: int = Field(..., ge=20, le=400)
    carbs_g: int = Field(..., ge=0, le=900)
    fat_g: int = Field(..., ge=10, le=300)
    note: str = Field("", max_length=600)

    model_config = {"extra": "allow"}


class PlanEditIn(BaseModel):
    targets: TargetsIn
    training: TrainingIn
    coach_notes: str = Field("", max_length=3000)


class MessageIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)


class SessionIn(BaseModel):
    duration_minutes: int = Field(..., ge=1, le=300)
    weight_kg: float | None = Field(None, gt=20, lt=300)
    notes: str = Field("", max_length=2000)


class ContestIn(BaseModel):
    division: str = Field(..., max_length=60)
    show_date: date
    activity: str = Field(..., max_length=80)
    body_fat: float | None = Field(None, ge=0, le=60)
    rules_notes: str = Field("", max_length=4000)
    shared_with_member: bool = False


# ---------------------------------------------------------------- today

@router.get("/today", dependencies=[Depends(require_feature("coaching"))])
def today_view(scope: Literal["gym", "mine"] = Query("gym"), user: User = StaffUser, db=Depends(get_db)):
    """The coaching queue for the whole gym, or only for the members assigned to this person."""
    cond, params = coach_scope_sql(user, mine=scope == "mine")
    today = today_for(user.timezone)
    p = {**params, "since": today - timedelta(days=14), "week": today - timedelta(days=7), "today": today}
    clients = db.execute(text(f"select count(*) from users u where {cond} and u.active"), p).scalar()
    review = db.execute(text(f"""
        select cp.id, cp.user_id, u.full_name, u.member_code, cp.flags, cp.created_at, cp.source
        from coaching_plans cp join users u on u.id = cp.user_id
        where cp.status = 'needs_review' and {cond} order by cp.created_at
    """), p).mappings().all()
    unread = db.execute(text(f"""
        select u.id as user_id, u.full_name, u.member_code, count(*) as unread, max(m.created_at) as last_at
        from messages m join users u on u.id = m.member_id
        where m.sender_kind = 'member' and m.read_by_coach_at is null and {cond}
        group by u.id, u.full_name, u.member_code order by last_at desc
    """), p).mappings().all()
    checkins = db.execute(text(f"""
        select c.id, c.user_id, u.full_name, u.member_code, c.week_of, c.weight_kg, c.workouts_done,
               c.workouts_planned, c.note
        from checkins c join users u on u.id = c.user_id
        where c.replied_at is null and c.created_at >= :since and {cond} order by c.created_at
    """), p).mappings().all()
    autopilot = db.execute(text(f"""
        select count(*) from coaching_plans cp join users u on u.id = cp.user_id
        where cp.source = 'autopilot' and cp.sent_by is null and cp.sent_at >= :week and {cond}
    """), p).scalar()
    refresh = db.execute(text(f"""
        select cp.user_id, u.full_name, u.member_code, cp.refresh_due, (cp.refresh_due - :today) as days_left
        from coaching_plans cp join users u on u.id = cp.user_id
        where cp.status = 'sent' and cp.refresh_due <= :today + 5 and {cond} order by cp.refresh_due
    """), p).mappings().all()
    return {
        "scope": scope,
        "kpi": {"clients": clients, "needs_review": len(review), "unread_messages": sum(r["unread"] for r in unread),
                "checkins_to_answer": len(checkins), "autopilot_sent_7d": autopilot, "refresh_due": len(refresh)},
        "needs_review": [dict(r) for r in review],
        "unread": [dict(r) for r in unread],
        "checkins": [{**dict(r), "weight_kg": float(r["weight_kg"])} for r in checkins],
        "refresh_due": [dict(r) for r in refresh],
    }


@router.get("/clients")
def clients(scope: Literal["gym", "mine"] | None = Query(None), user: User = StaffUser, db=Depends(get_db)):
    """Trainers default to the members assigned to them; owners to everyone."""
    scope = scope or ("gym" if user.role == "admin" else "mine")
    cond, params = coach_scope_sql(user, mine=scope == "mine")
    rows = db.execute(text(f"""
        select u.id, u.full_name, u.member_code, u.active,
          (select count(*) from messages m where m.member_id = u.id and m.sender_kind = 'member' and m.read_by_coach_at is null) as unread,
          (select max(week_of) from checkins c where c.user_id = u.id) as last_checkin,
          (select status from coaching_plans cp where cp.user_id = u.id and cp.status in ('needs_review', 'sent')
             order by case cp.status when 'needs_review' then 0 else 1 end limit 1) as plan_status,
          exists(select 1 from member_profiles mp where mp.user_id = u.id) as has_profile,
          tr.full_name as coach_name
        from users u
        left join coach_assignments ca on ca.member_id = u.id
        left join users tr on tr.id = ca.trainer_id
        where {cond} and u.active order by u.full_name
    """), params).mappings().all()
    return [dict(r) for r in rows]


@router.get("/clients/{member_id}")
def client_record(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    client = ensure_client(db, user, mid)
    today = today_for(user.timezone)
    plans = db.execute(text("""
        select id, version, status, source, engine, data, flags, created_at, sent_at, refresh_due
        from coaching_plans where user_id = :u and status in ('needs_review', 'sent') order by version desc
    """), {"u": mid}).mappings().all()
    checkins = db.execute(text("""
        select id, week_of, weight_kg, workouts_done, workouts_planned, note, replied_at
        from checkins where user_id = :u order by week_of desc limit 26
    """), {"u": mid}).mappings().all()
    sessions = db.execute(text("""
        select l.session_date, l.duration_minutes, l.weight_kg, l.notes, tr.full_name as trainer_name
        from pt_logs l join users tr on tr.id = l.trainer_id where l.client_id = :u order by l.session_date desc limit 30
    """), {"u": mid}).mappings().all()
    contest = db.execute(text("select * from contest_preps where user_id = :u"), {"u": mid}).mappings().first()
    visits = db.execute(text("""
        select count(*) from attendance_sessions where user_id = :u and session_date > :d
    """), {"u": mid, "d": today - timedelta(days=30)}).scalar()
    return {
        **client,
        "profile": load_profile(db, mid),
        "membership": membership_status(db, mid, today),
        "visits_30d": visits,
        "plans": [dict(p) for p in plans],
        "checkins": [{**dict(c), "weight_kg": float(c["weight_kg"])} for c in checkins],
        "pt_sessions": [{**dict(s), "weight_kg": float(s["weight_kg"]) if s["weight_kg"] is not None else None} for s in sessions],
        "contest": dict(contest) if contest else None,
        "divisions": DIVISIONS,
    }


# ---------------------------------------------------------------- plans

@router.post("/clients/{member_id}/plans/regenerate", status_code=201, dependencies=[Depends(require_feature("coaching"))])
def regenerate(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    profile = load_profile(db, mid)
    if profile is None:
        raise HTTPException(409, "This member hasn't answered the questions yet")
    plan, flags, engine = plan_engine.generate(profile, "pro")
    result = create_plan(db, user.tenant_id, mid, plan, flags, engine=engine, source="coach", send=False,
                         sent_by=None, today=today_for(user.timezone))
    db.commit()
    return result


@router.post("/clients/{member_id}/plans", status_code=201, dependencies=[Depends(require_feature("coaching"))])
def save_draft(member_id: str, body: PlanEditIn, user: User = StaffUser, db=Depends(get_db)):
    """Saves the coach's edited plan as the member's draft. Meals and other generated parts are kept."""
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    base = db.execute(text("""
        select data, flags, engine from coaching_plans where user_id = :u and status in ('needs_review', 'sent')
        order by case status when 'needs_review' then 0 else 1 end limit 1
    """), {"u": mid}).mappings().first()
    data = dict(base["data"]) if base else {"about": "", "meals": None, "disclaimer": ""}
    edit = body.model_dump()
    data["targets"] = {**(data.get("targets") or {}), **edit["targets"]}
    data["training"] = {**(data.get("training") or {}), **edit["training"]}
    data["coach_notes"] = edit["coach_notes"]
    result = create_plan(db, user.tenant_id, mid, data, list(base["flags"]) if base else [],
                         engine=base["engine"] if base else "coach", source="coach", send=False, sent_by=None,
                         today=today_for(user.timezone))
    db.commit()
    return result


@router.post("/plans/{plan_id}/send", dependencies=[Depends(require_feature("coaching"))])
def send(plan_id: str, user: User = StaffUser, db=Depends(get_db)):
    pid = parse_uuid(plan_id)
    row = db.execute(text("select user_id from coaching_plans where id = :p and tenant_id = :t"),
                     {"p": pid, "t": user.tenant_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "Plan not found")
    ensure_client(db, user, str(row["user_id"]))
    send_plan(db, user.tenant_id, str(row["user_id"]), pid, user.id, today_for(user.timezone))
    db.commit()
    return {"ok": True}


@router.post("/plans/{plan_id}/discard", dependencies=[Depends(require_feature("coaching"))])
def discard(plan_id: str, user: User = StaffUser, db=Depends(get_db)):
    pid = parse_uuid(plan_id)
    row = db.execute(text("select user_id from coaching_plans where id = :p and tenant_id = :t and status = 'needs_review'"),
                     {"p": pid, "t": user.tenant_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "Draft not found")
    ensure_client(db, user, str(row["user_id"]))
    db.execute(text("update coaching_plans set status = 'discarded' where id = :p"), {"p": pid})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- messages and check-ins

@router.get("/clients/{member_id}/messages", dependencies=[Depends(require_feature("coaching"))])
def thread(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    rows = db.execute(text("""
        select m.id, m.sender_kind, m.body, m.created_at, s.full_name as sender_name
        from messages m left join users s on s.id = m.sender_id
        where m.member_id = :u order by m.created_at desc limit 200
    """), {"u": mid}).mappings().all()
    db.execute(text("""update messages set read_by_coach_at = now()
                       where member_id = :u and sender_kind = 'member' and read_by_coach_at is null"""), {"u": mid})
    db.commit()
    return [dict(r) for r in reversed(rows)]


@router.post("/clients/{member_id}/messages", status_code=201, dependencies=[Depends(require_feature("coaching"))])
def reply(member_id: str, body: MessageIn, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    db.execute(text("""
        insert into messages (tenant_id, member_id, sender_id, sender_kind, body, read_by_coach_at)
        values (:t, :m, :s, 'coach', :b, now())
    """), {"t": user.tenant_id, "m": mid, "s": user.id, "b": body.body.strip()})
    db.execute(text("""update messages set read_by_coach_at = now()
                       where member_id = :u and sender_kind = 'member' and read_by_coach_at is null"""), {"u": mid})
    db.commit()
    return {"ok": True}


@router.post("/checkins/{checkin_id}/reply", dependencies=[Depends(require_feature("coaching"))])
def reply_checkin(checkin_id: str, body: MessageIn, user: User = StaffUser, db=Depends(get_db)):
    cid = parse_uuid(checkin_id)
    row = db.execute(text("select user_id, week_of from checkins where id = :c and tenant_id = :t"),
                     {"c": cid, "t": user.tenant_id}).mappings().first()
    if row is None:
        raise HTTPException(404, "Check-in not found")
    mid = str(row["user_id"])
    ensure_client(db, user, mid)
    db.execute(text("""
        insert into messages (tenant_id, member_id, sender_id, sender_kind, body, read_by_coach_at)
        values (:t, :m, :s, 'coach', :b, now())
    """), {"t": user.tenant_id, "m": mid, "s": user.id,
           "b": f"About your check-in for the week of {row['week_of']:%d %b}: {body.body.strip()}"})
    db.execute(text("update checkins set replied_at = now(), replied_by = :by where id = :c"), {"c": cid, "by": user.id})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- PT sessions

@router.post("/clients/{member_id}/sessions", status_code=201)
def log_session(member_id: str, body: SessionIn, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    db.execute(text("""
        insert into pt_logs (tenant_id, trainer_id, client_id, duration_minutes, weight_kg, notes)
        values (:t, :tr, :c, :d, :w, :n)
    """), {"t": user.tenant_id, "tr": user.id, "c": mid, "d": body.duration_minutes, "w": body.weight_kg, "n": body.notes.strip()})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- contest prep

@router.put("/clients/{member_id}/contest", dependencies=[Depends(require_feature("contest_prep"))])
def save_contest(member_id: str, body: ContestIn, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    ensure_client(db, user, mid)
    today = today_for(user.timezone)
    if body.show_date <= today:
        raise HTTPException(422, "The show date must be in the future")
    import json

    schedule = draft_contest_schedule(body.show_date, today)
    db.execute(text("""
        insert into contest_preps (user_id, tenant_id, division, show_date, activity, body_fat, rules_notes,
                                   schedule, shared_with_member, updated_at)
        values (:u, :t, :d, :s, :a, :bf, :r, cast(:sch as jsonb), :sh, now())
        on conflict (user_id) do update set division = excluded.division, show_date = excluded.show_date,
          activity = excluded.activity, body_fat = excluded.body_fat, rules_notes = excluded.rules_notes,
          schedule = excluded.schedule, shared_with_member = excluded.shared_with_member, updated_at = now()
    """), {"u": mid, "t": user.tenant_id, "d": body.division, "s": body.show_date, "a": body.activity,
           "bf": body.body_fat, "r": body.rules_notes, "sch": json.dumps(schedule), "sh": body.shared_with_member})
    if body.shared_with_member:
        system_message(db, user.tenant_id, mid, f"Your contest prep timeline for {body.division} on "
                                                 f"{body.show_date:%d %b %Y} is ready. Open My plan to see it.")
    db.commit()
    return {"ok": True, "schedule": schedule}
