"""Shared coaching logic: who coaches whom, plan versions, system messages."""
import json
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import text

from .. import plan_engine
from ..config import settings
from ..security import User

PROFILE_FIELDS = ("age", "sex", "height_cm", "weight_kg", "goal", "experience", "days_per_week", "diet", "conditions", "pains")


def coach_scope_sql(user: User, alias: str = "u", mine: bool = False) -> tuple[str, dict]:
    """
    Owners and trainers can coach any member of their gym. `mine` narrows it to the members assigned to
    this person (for a trainer's "My clients" list and queue).
    """
    cond = f"{alias}.tenant_id = :scope_t and {alias}.role = 'member'"
    if not mine:
        return cond, {"scope_t": user.tenant_id}
    return (
        f"{cond} and exists (select 1 from coach_assignments ca where ca.member_id = {alias}.id and ca.trainer_id = :scope_c)",
        {"scope_t": user.tenant_id, "scope_c": user.id},
    )


def ensure_client(db, user: User, member_id: str) -> dict:
    cond, params = coach_scope_sql(user)
    row = db.execute(
        text(f"select u.id, u.full_name, u.member_code from users u where u.id = :m and {cond}"),
        {"m": member_id, **params},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Member not found in this gym")
    return dict(row)


def save_member_profile(db, tenant_id: str, user_id: str, data: dict) -> None:
    """Questionnaire answers, from the member themselves or entered by staff at onboarding."""
    db.execute(
        text("""
            insert into member_profiles (user_id, tenant_id, age, sex, height_cm, weight_kg, goal, experience,
                                         days_per_week, diet, conditions, pains, notes, updated_at)
            values (:u, :t, :age, :sex, :height_cm, :weight_kg, :goal, :experience, :days_per_week, :diet,
                    :conditions, :pains, :notes, now())
            on conflict (user_id) do update set age = excluded.age, sex = excluded.sex,
              height_cm = excluded.height_cm, weight_kg = excluded.weight_kg, goal = excluded.goal,
              experience = excluded.experience, days_per_week = excluded.days_per_week, diet = excluded.diet,
              conditions = excluded.conditions, pains = excluded.pains,
              notes = case when excluded.notes = '' then member_profiles.notes else excluded.notes end,
              updated_at = now()
        """),
        {"notes": "", **data, "u": user_id, "t": tenant_id},
    )


def system_message(db, tenant_id: str, member_id: str, body: str) -> None:
    db.execute(
        text("""
            insert into messages (tenant_id, member_id, sender_kind, body, read_by_coach_at)
            values (:t, :m, 'system', :b, now())
        """),
        {"t": tenant_id, "m": member_id, "b": body},
    )


def load_profile(db, member_id: str) -> dict | None:
    row = db.execute(text("select * from member_profiles where user_id = :u"), {"u": member_id}).mappings().first()
    if row is None:
        return None
    return {k: (list(row[k]) if k in ("conditions", "pains") else row[k]) for k in PROFILE_FIELDS}


def _next_version(db, member_id: str) -> int:
    return db.execute(
        text("select coalesce(max(version), 0) + 1 from coaching_plans where user_id = :u"), {"u": member_id}
    ).scalar()


def create_plan(db, tenant_id: str, member_id: str, data: dict, flags: list[str], *, engine: str,
                source: str, send: bool, sent_by: str | None, today: date) -> dict:
    # An unsent draft is replaced by the new one so coaches only ever see one draft per member.
    db.execute(
        text("update coaching_plans set status = 'discarded' where user_id = :u and status = 'needs_review'"),
        {"u": member_id},
    )
    version = _next_version(db, member_id)
    row = db.execute(
        text("""
            insert into coaching_plans (tenant_id, user_id, version, status, source, engine, data, flags)
            values (:t, :u, :v, 'needs_review', :s, :e, cast(:d as jsonb), :f)
            returning id
        """),
        {"t": tenant_id, "u": member_id, "v": version, "s": source, "e": engine, "d": json.dumps(data), "f": flags},
    ).scalar()
    if send:
        send_plan(db, tenant_id, member_id, str(row), sent_by, today)
    return {"id": str(row), "version": version, "status": "sent" if send else "needs_review", "flags": flags}


def send_plan(db, tenant_id: str, member_id: str, plan_id: str, sent_by: str | None, today: date) -> None:
    db.execute(
        text("update coaching_plans set status = 'superseded' where user_id = :u and status = 'sent'"),
        {"u": member_id},
    )
    found = db.execute(
        text("""
            update coaching_plans set status = 'sent', sent_at = now(), sent_by = :b, refresh_due = :r
            where id = :p and user_id = :u and status = 'needs_review' returning id
        """),
        {"b": sent_by, "r": today + timedelta(days=settings.plan_refresh_days), "p": plan_id, "u": member_id},
    ).first()
    if found is None:
        raise HTTPException(409, "Only a draft plan can be sent")
    system_message(db, tenant_id, member_id, "Your new plan is ready. Open My plan to see it.")


def autopilot_from_profile(db, tenant_id: str, member_id: str, today: date) -> dict:
    """Builds a plan from the member's answers. Sent straight away unless there are health flags."""
    from ..tiers import tier_for

    profile = load_profile(db, member_id)
    tier = tier_for(db, tenant_id)
    plan, flags, engine = plan_engine.generate(profile, tier, cycle=_next_version(db, member_id) - 1)
    autopilot = db.execute(text("select autopilot_plans from tenants where id = :t"), {"t": tenant_id}).scalar()
    # Free gyms have no coach review step, so the basic plan (which already avoids painful joints and
    # tells the member to speak to a trainer) is always sent.
    send = True if tier != "pro" else bool(autopilot) and not flags
    result = create_plan(db, tenant_id, member_id, plan, flags, engine=engine, source="autopilot",
                         send=send, sent_by=None, today=today)
    if not send:
        reason = "a coach reviews every plan at this gym" if not autopilot else "you mentioned a health condition or pain"
        system_message(db, tenant_id, member_id,
                       f"Thanks! Your coach will check your plan before you get it, because {reason}. "
                       "You'll get a message here when it's ready.")
    return result


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ---------------------------------------------------------------- contest prep

DIVISIONS = [
    "Men's Physique", "Classic Physique", "Men's Bodybuilding", "Bikini Fitness",
    "Women's Wellness", "Women's Figure", "Women's Physique", "Other",
]


def draft_contest_schedule(show_date: date, today: date) -> list[dict]:
    """A general timeline the coach reviews before the member sees it."""
    def at(weeks_out: int) -> date:
        return show_date - timedelta(weeks=weeks_out)

    steps = [
        (20, "Prep starts", "Set a steady calorie deficit. Aim to lose about 0.5 to 1% of body weight a week. Weekly check-in with photos in the same light."),
        (16, "Confirm the show", "Register with the federation, confirm the division, class limits, attire and tanning rules with the organizer."),
        (12, "Posing practice", "Practise mandatory poses and quarter turns 3 times a week. Film from the judges' angle."),
        (8, "Mid-prep review", "Coach reviews rate of loss, training performance and recovery. Adjust food or cardio in small steps."),
        (6, "Stage kit", "Order stage wear that meets the division rules. Book tanning if the show uses an official tanner."),
        (4, "Peak conditioning", "Posing every day for 15 to 20 minutes. Keep training and food consistent. No water cutting or diuretics."),
        (2, "Logistics", "Travel and stay booked. Check the athlete meeting time, weigh-in or height check, and prejudging schedule."),
        (1, "Show week", "Keep meals familiar, sleep well, practise the routine. Follow only the plan agreed with your coach."),
        (0, "Show day", "Arrive early for check-in. Pump-up plan and snacks agreed with your coach."),
        (-2, "After the show", "Bring calories back up towards maintenance over 4 to 8 weeks. Recovery check-in with your coach."),
    ]
    out = []
    for weeks, title, detail in steps:
        d = at(weeks)
        if weeks > 0 and d < today:
            continue
        out.append({"date": d.isoformat(), "weeks_out": weeks, "title": title, "detail": detail})
    return out


# ---------------------------------------------------------------- 30-day refresh

def run_plan_refresh(db, today_by_tz) -> dict:
    """
    Plans run for 30 days. Once a plan's `refresh_due` date has passed, a new one is built from the member's
    answers (with their latest weigh-in) and sent, or left as a draft for the coach when a health flag needs a
    person to look at it. Called by the daily job; one member failing never stops the rest.
    """
    rows = db.execute(text("""
        select cp.user_id, cp.tenant_id, t.timezone
        from coaching_plans cp
        join users u on u.id = cp.user_id and u.active
        join tenants t on t.id = cp.tenant_id and t.active
        where cp.status = 'sent' and cp.refresh_due is not null
          and exists (select 1 from member_profiles mp where mp.user_id = cp.user_id)
          and not exists (select 1 from coaching_plans d where d.user_id = cp.user_id and d.status = 'needs_review')
    """)).mappings().all()
    refreshed = failed = 0
    for r in rows:
        today = today_by_tz(r["timezone"])
        due = db.execute(text("select refresh_due from coaching_plans where user_id = :u and status = 'sent'"),
                         {"u": r["user_id"]}).scalar()
        if due is None or due > today:
            continue
        try:
            with db.begin_nested():
                db.execute(text("""
                    update member_profiles set weight_kg = c.weight_kg, updated_at = now()
                    from (select weight_kg from checkins where user_id = :u order by week_of desc limit 1) c
                    where member_profiles.user_id = :u
                      and exists (select 1 from checkins x where x.user_id = :u and x.week_of > :since)
                """), {"u": r["user_id"], "since": today - timedelta(days=settings.plan_refresh_days)})
                autopilot_from_profile(db, str(r["tenant_id"]), str(r["user_id"]), today)
            refreshed += 1
        except Exception:
            failed += 1
    return {"plans_refreshed": refreshed, "plans_failed": failed}
