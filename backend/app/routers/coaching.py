"""Member side of coaching: questionnaire, my plan, weekly check-ins, messages."""
from datetime import date, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from ..common import today_for
from ..db import get_db
from ..tiers import require_feature
from ..plan_engine.library import CONDITIONS, DIET_LABELS, GOAL_LABELS, PAINS
from ..security import MemberUser, User
from ..services.coaching import autopilot_from_profile, week_start
from ..services.pdf import plan_pdf

router = APIRouter(prefix="/coaching", tags=["coaching"])


class ProfileIn(BaseModel):
    age: int = Field(..., ge=14, le=90)
    sex: Literal["female", "male"]
    height_cm: float = Field(..., ge=120, le=230)
    weight_kg: float = Field(..., ge=30, le=250)
    goal: Literal["lose_fat", "build_muscle", "get_stronger", "stay_fit"]
    experience: Literal["beginner", "intermediate", "advanced"]
    days_per_week: int = Field(..., ge=2, le=6)
    diet: Literal["veg", "eggetarian", "non_veg", "jain", "vegan"]
    conditions: list[str] = Field(default_factory=list, max_length=len(CONDITIONS))
    pains: list[str] = Field(default_factory=list, max_length=len(PAINS))

    @field_validator("conditions")
    @classmethod
    def _cond(cls, v):
        bad = set(v) - set(CONDITIONS)
        if bad:
            raise ValueError(f"Unknown condition: {', '.join(sorted(bad))}")
        return sorted(set(v))

    @field_validator("pains")
    @classmethod
    def _pain(cls, v):
        bad = set(v) - set(PAINS)
        if bad:
            raise ValueError(f"Unknown pain area: {', '.join(sorted(bad))}")
        return sorted(set(v))


class CheckinIn(BaseModel):
    week_of: date | None = None
    weight_kg: float = Field(..., ge=30, le=250)
    workouts_done: int = Field(..., ge=0, le=14)
    note: str = Field("", max_length=1000)


class MessageIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)


@router.get("/questions")
def questions(user: User = MemberUser):
    return {
        "goals": GOAL_LABELS,
        "diets": DIET_LABELS,
        "experience": {"beginner": "Beginner (under 6 months)", "intermediate": "Intermediate (6 months to 2 years)",
                       "advanced": "Advanced (2 years or more)"},
        "conditions": CONDITIONS,
        "pains": PAINS,
    }


@router.get("/profile")
def get_profile(user: User = MemberUser, db=Depends(get_db)):
    row = db.execute(text("select * from member_profiles where user_id = :u"), {"u": user.id}).mappings().first()
    if row is None:
        return None
    d = dict(row)
    d.pop("tenant_id", None)
    return {**d, "height_cm": float(d["height_cm"]), "weight_kg": float(d["weight_kg"])}


@router.put("/profile")
def save_profile(body: ProfileIn, user: User = MemberUser, db=Depends(get_db)):
    """Saving the questionnaire builds a fresh plan."""
    db.execute(
        text("""
            insert into member_profiles (user_id, tenant_id, age, sex, height_cm, weight_kg, goal, experience,
                                         days_per_week, diet, conditions, pains, updated_at)
            values (:u, :t, :age, :sex, :height_cm, :weight_kg, :goal, :experience, :days_per_week, :diet,
                    :conditions, :pains, now())
            on conflict (user_id) do update set age = excluded.age, sex = excluded.sex,
              height_cm = excluded.height_cm, weight_kg = excluded.weight_kg, goal = excluded.goal,
              experience = excluded.experience, days_per_week = excluded.days_per_week, diet = excluded.diet,
              conditions = excluded.conditions, pains = excluded.pains, updated_at = now()
        """),
        {**body.model_dump(), "u": user.id, "t": user.tenant_id},
    )
    result = autopilot_from_profile(db, user.tenant_id, user.id, today_for(user.timezone))
    db.commit()
    return result


def _current_plan(db, user_id: str):
    return db.execute(
        text("""
            select p.id, p.version, p.data, p.sent_at, p.refresh_due, p.source, p.created_at, s.full_name as sent_by_name
            from coaching_plans p left join users s on s.id = p.sent_by
            where p.user_id = :u and p.status = 'sent'
        """),
        {"u": user_id},
    ).mappings().first()


@router.get("/plan")
def my_plan(user: User = MemberUser, db=Depends(get_db)):
    plan = _current_plan(db, user.id)
    pending = db.execute(
        text("select count(*) from coaching_plans where user_id = :u and status = 'needs_review'"), {"u": user.id}
    ).scalar()
    return {"plan": dict(plan) if plan else None, "pending_review": pending > 0}


@router.get("/plan.pdf", dependencies=[Depends(require_feature("plan_pdf"))])
def my_plan_pdf(user: User = MemberUser, db=Depends(get_db)):
    plan = _current_plan(db, user.id)
    if plan is None:
        raise HTTPException(404, "You don't have a plan yet")
    sent_local = plan["sent_at"].astimezone(ZoneInfo(user.timezone))
    pdf = plan_pdf(user.full_name, user.tenant_name, plan["data"], f"{sent_local:%d %b %Y}")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="my-plan-v{plan["version"]}.pdf"'})


@router.get("/checkins", dependencies=[Depends(require_feature("coaching"))])
def my_checkins(user: User = MemberUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select id, week_of, weight_kg, workouts_done, workouts_planned, note, replied_at, created_at
            from checkins where user_id = :u order by week_of desc limit 52
        """),
        {"u": user.id},
    ).mappings().all()
    return [{**dict(r), "weight_kg": float(r["weight_kg"])} for r in rows]


@router.post("/checkins", dependencies=[Depends(require_feature("coaching"))])
def save_checkin(body: CheckinIn, user: User = MemberUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    week = week_start(body.week_of or today)
    if week > today or week < week_start(today) - timedelta(weeks=4):
        raise HTTPException(422, "You can check in for this week or the last 4 weeks")
    planned = db.execute(
        text("select days_per_week from member_profiles where user_id = :u"), {"u": user.id}
    ).scalar() or 3
    db.execute(
        text("""
            insert into checkins (tenant_id, user_id, week_of, weight_kg, workouts_done, workouts_planned, note)
            values (:t, :u, :w, :kg, :done, :plan, :n)
            on conflict (user_id, week_of) do update set weight_kg = excluded.weight_kg,
              workouts_done = excluded.workouts_done, note = excluded.note, replied_at = null, created_at = now()
        """),
        {"t": user.tenant_id, "u": user.id, "w": week, "kg": body.weight_kg, "done": body.workouts_done,
         "plan": planned, "n": body.note.strip()},
    )
    db.commit()
    return {"ok": True, "week_of": week.isoformat()}


@router.get("/messages", dependencies=[Depends(require_feature("coaching"))])
def my_messages(user: User = MemberUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select m.id, m.sender_kind, m.body, m.created_at, s.full_name as sender_name
            from messages m left join users s on s.id = m.sender_id
            where m.member_id = :u order by m.created_at desc limit 200
        """),
        {"u": user.id},
    ).mappings().all()
    db.execute(
        text("update messages set read_by_member_at = now() where member_id = :u and read_by_member_at is null and sender_kind <> 'member'"),
        {"u": user.id},
    )
    db.commit()
    coach = db.execute(
        text("select tr.full_name from coach_assignments ca join users tr on tr.id = ca.trainer_id where ca.member_id = :u"),
        {"u": user.id},
    ).scalar()
    return {"coach_name": coach, "messages": [dict(r) for r in reversed(rows)]}


@router.post("/messages", status_code=201, dependencies=[Depends(require_feature("coaching"))])
def send_message(body: MessageIn, user: User = MemberUser, db=Depends(get_db)):
    recent = db.execute(
        text("select count(*) from messages where member_id = :u and sender_kind = 'member' and created_at > now() - interval '1 minute'"),
        {"u": user.id},
    ).scalar()
    if recent >= 10:
        raise HTTPException(429, "You're sending messages too quickly. Please wait a minute.")
    db.execute(
        text("""insert into messages (tenant_id, member_id, sender_id, sender_kind, body, read_by_member_at)
                values (:t, :u, :u, 'member', :b, now())"""),
        {"t": user.tenant_id, "u": user.id, "b": body.body.strip()},
    )
    db.commit()
    return {"ok": True}


@router.get("/summary")
def member_summary(user: User = MemberUser, db=Depends(get_db)):
    """Badge counts and onboarding state for the member home screen."""
    row = db.execute(
        text("""
            select
              exists(select 1 from member_profiles where user_id = :u) as has_profile,
              (select count(*) from messages where member_id = :u and sender_kind <> 'member' and read_by_member_at is null) as unread,
              exists(select 1 from coaching_plans where user_id = :u and status = 'sent') as has_plan,
              exists(select 1 from checkins where user_id = :u and week_of = :w) as checked_in_this_week,
              exists(select 1 from contest_preps where user_id = :u and shared_with_member) as has_contest
        """),
        {"u": user.id, "w": week_start(today_for(user.timezone))},
    ).mappings().first()
    return dict(row)


@router.get("/contest", dependencies=[Depends(require_feature("contest_prep"))])
def my_contest(user: User = MemberUser, db=Depends(get_db)):
    row = db.execute(
        text("""select division, show_date, activity, rules_notes, schedule from contest_preps
                where user_id = :u and shared_with_member"""),
        {"u": user.id},
    ).mappings().first()
    return dict(row) if row else None
