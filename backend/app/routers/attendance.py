"""
Member check-in, app-time heartbeats, workout logs and the daily streak.

App time is measured by the server: each ping credits the real time since the previous ping (capped),
so sending pings faster or claiming more seconds does not add time. Logged workout minutes can't add
up to more than the time since check-in.
"""
import json
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import GeoIn, check_at_gym, require_at_gym, today_for
from ..config import settings
from ..db import get_db
from ..security import AnyUser, StaffUser, User
from ..services.gamification import award_badges, award_rewards
from ..services.levels import add_xp, check_challenges
from ..services.streaks import Streak, count_day, streak_state

router = APIRouter(prefix="/attendance", tags=["attendance"])

SLACK_MINUTES = 10  # allowance for a workout started just before checking in


class WorkoutIn(BaseModel):
    kind: Literal["strength", "cardio", "hiit", "other"]
    minutes: int = Field(..., ge=1, le=300)


def _session(db, user_id: str, day):
    return db.execute(
        text("select * from attendance_sessions where user_id = :u and session_date = :d"),
        {"u": user_id, "d": day},
    ).mappings().first()


def _work_today(db, user_id: str, day) -> dict:
    row = db.execute(
        text("""
            select count(*) filter (where minutes >= :min_w) as counted,
                   count(*) as logged,
                   coalesce(sum(minutes) filter (where kind in ('cardio', 'hiit')), 0) as cardio,
                   coalesce(sum(minutes), 0) as total_minutes
            from workout_logs where user_id = :u and session_date = :d
        """),
        {"u": user_id, "d": day, "min_w": settings.streak_min_workout_minutes},
    ).mappings().first()
    return dict(row)


def rest_days_for(db, tenant_id: str) -> int:
    return db.execute(text("select streak_rest_days from tenants where id = :t"), {"t": tenant_id}).scalar() or 0


def evaluate_streak(db, tenant_id: str, user_id: str, day) -> None:
    s = db.execute(
        text("select id, app_seconds, qualified from attendance_sessions where user_id = :u and session_date = :d for update"),
        {"u": user_id, "d": day},
    ).mappings().first()
    if s is None or s["qualified"]:
        return
    w = _work_today(db, user_id, day)
    enough_time = s["app_seconds"] >= settings.streak_min_app_seconds
    enough_work = w["counted"] >= settings.streak_min_workouts or w["cardio"] >= settings.streak_min_cardio_minutes
    if not (enough_time and enough_work):
        return
    db.execute(text("update attendance_sessions set qualified = true where id = :id"), {"id": s["id"]})
    row = db.execute(text("select * from member_streaks where user_id = :u for update"), {"u": user_id}).mappings().first()
    st = count_day(Streak.from_row(dict(row) if row else None), day, rest_days_for(db, tenant_id))
    save_streak(db, tenant_id, user_id, st)
    tz = db.execute(text("select timezone from tenants where id = :t"), {"t": tenant_id}).scalar()
    award_badges(db, tenant_id, user_id, tz, ("freeze_saved",) if st.froze else ())
    award_rewards(db, tenant_id, user_id, day)
    add_xp(db, tenant_id, user_id, "counted_day", day.isoformat())
    check_challenges(db, tenant_id, user_id, day)


def save_streak(db, tenant_id: str, user_id: str, st: Streak) -> None:
    row = st.to_row()
    db.execute(text("""
        insert into member_streaks (user_id, tenant_id, current_streak, longest_streak, last_qualified_on, start_on,
                                    freezes, freeze_progress, recent, keep_by, freeze_from)
        values (:u, :t, :current_streak, :longest_streak, :last_qualified_on, :start_on, :freezes, :freeze_progress,
                cast(:recent as jsonb), :keep_by, :freeze_from)
        on conflict (user_id) do update set current_streak = excluded.current_streak,
          longest_streak = excluded.longest_streak, last_qualified_on = excluded.last_qualified_on,
          start_on = excluded.start_on, freezes = excluded.freezes, freeze_progress = excluded.freeze_progress,
          recent = excluded.recent, keep_by = excluded.keep_by, freeze_from = excluded.freeze_from
    """), {**row, "recent": json.dumps(row["recent"]), "u": user_id, "t": tenant_id})


def status_for(db, user_id: str, day) -> dict:
    s = _session(db, user_id, day)
    w = _work_today(db, user_id, day)
    rest = db.execute(text("select t.streak_rest_days from users u join tenants t on t.id = u.tenant_id where u.id = :u"),
                      {"u": user_id}).scalar() or 0
    row = db.execute(text("select * from member_streaks where user_id = :u"), {"u": user_id}).mappings().first()
    state = streak_state(Streak.from_row(dict(row) if row else None), day, rest)
    week = db.execute(
        text("""
            select session_date, qualified from attendance_sessions
            where user_id = :u and session_date > :d order by session_date
        """),
        {"u": user_id, "d": day - timedelta(days=7)},
    ).mappings().all()
    return {
        "checked_in": bool(s and s["left_at"] is None),
        "entered_at": s["entered_at"].isoformat() if s else None,
        "app_minutes": (s["app_seconds"] // 60) if s else 0,
        "workouts_today": w["counted"],
        "workouts_logged": w["logged"],
        "cardio_minutes_today": int(w["cardio"]),
        "qualified_today": bool(s and s["qualified"]),
        "requirements": {
            "app_minutes": settings.streak_min_app_seconds // 60,
            "workouts": settings.streak_min_workouts,
            "workout_min_minutes": settings.streak_min_workout_minutes,
            "cardio_minutes": settings.streak_min_cardio_minutes,
        },
        "current_streak": state["current"],
        "longest_streak": state["longest"],
        "streak": state,
        "last_7_days": [{"date": r["session_date"].isoformat(), "qualified": r["qualified"]} for r in week],
    }


@router.post("/checkin")
def check_in(body: GeoIn, user: User = AnyUser, db=Depends(get_db)):
    require_at_gym(db, user.tenant_id, body.latitude, body.longitude)
    day = today_for(user.timezone)
    db.execute(
        text("""
            insert into attendance_sessions (tenant_id, user_id, session_date) values (:t, :u, :d)
            on conflict (user_id, session_date) do update set left_at = null, last_seen_at = now()
        """),
        {"t": user.tenant_id, "u": user.id, "d": day},
    )
    if user.role == "member":
        add_xp(db, user.tenant_id, user.id, "visit", day.isoformat())
        award_badges(db, user.tenant_id, user.id, user.timezone)
        award_rewards(db, user.tenant_id, user.id, day)
        check_challenges(db, user.tenant_id, user.id, day)
    db.commit()
    return status_for(db, user.id, day)


@router.post("/ping")
def ping(body: GeoIn, user: User = AnyUser, db=Depends(get_db)):
    """Sent about once a minute while the app is open. Leaving the geofence ends the visit."""
    day = today_for(user.timezone)
    s = _session(db, user.id, day)
    if s is None or s["left_at"] is not None:
        raise HTTPException(409, "You are not checked in at the gym")
    inside, _ = check_at_gym(db, user.tenant_id, body.latitude, body.longitude)
    if not inside:
        db.execute(text("update attendance_sessions set left_at = now() where id = :id"), {"id": s["id"]})
        db.commit()
        return status_for(db, user.id, day)
    db.execute(
        text("""
            update attendance_sessions
            set app_seconds = app_seconds + least(greatest(extract(epoch from now() - last_seen_at), 0)::int, :cap),
                last_seen_at = now()
            where id = :id
        """),
        {"cap": settings.ping_cap_seconds, "id": s["id"]},
    )
    evaluate_streak(db, user.tenant_id, user.id, day)
    db.commit()
    return status_for(db, user.id, day)


@router.post("/checkout")
def check_out(user: User = AnyUser, db=Depends(get_db)):
    day = today_for(user.timezone)
    db.execute(
        text("update attendance_sessions set left_at = now() where user_id = :u and session_date = :d and left_at is null"),
        {"u": user.id, "d": day},
    )
    db.commit()
    return status_for(db, user.id, day)


@router.post("/workouts")
def log_workout(body: WorkoutIn, user: User = AnyUser, db=Depends(get_db)):
    day = today_for(user.timezone)
    s = _session(db, user.id, day)
    if s is None or s["left_at"] is not None:
        raise HTTPException(409, "Check in at the gym before logging workouts")
    elapsed = db.execute(
        text("select extract(epoch from now() - :e) / 60"), {"e": s["entered_at"]}
    ).scalar()
    already = _work_today(db, user.id, day)["total_minutes"]
    if already + body.minutes > float(elapsed) + SLACK_MINUTES:
        allowed = max(0, int(float(elapsed) + SLACK_MINUTES - already))
        raise HTTPException(
            409, f"You've been checked in for {int(elapsed)} minutes, so you can log up to {allowed} more minutes right now."
        )
    db.execute(
        text("""insert into workout_logs (tenant_id, user_id, session_date, kind, minutes)
                values (:t, :u, :d, :k, :m)"""),
        {"t": user.tenant_id, "u": user.id, "d": day, "k": body.kind, "m": body.minutes},
    )
    evaluate_streak(db, user.tenant_id, user.id, day)
    db.commit()
    return status_for(db, user.id, day)


@router.get("/me")
def my_attendance(user: User = AnyUser, db=Depends(get_db)):
    return status_for(db, user.id, today_for(user.timezone))


@router.get("/day")
def attendance_for_day(day: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), user: User = StaffUser, db=Depends(get_db)):
    from datetime import date as Date

    target = Date.fromisoformat(day) if day else today_for(user.timezone)
    rows = db.execute(
        text("""
            select s.user_id, u.full_name, u.member_code, u.role, s.entered_at, s.left_at,
                   round(s.app_seconds / 60.0) as app_minutes, s.qualified,
                   coalesce(ms.current_streak, 0) as current_streak,
                   (select count(*) from workout_logs w where w.user_id = s.user_id and w.session_date = s.session_date) as workouts
            from attendance_sessions s
            join users u on u.id = s.user_id
            left join member_streaks ms on ms.user_id = s.user_id
            where s.tenant_id = :t and s.session_date = :d
            order by s.entered_at desc
        """),
        {"t": user.tenant_id, "d": target},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/streaks")
def streaks(user: User = StaffUser, db=Depends(get_db)):
    """Every active member's streak today, for the floor: who's on a run, who must train today, who broke it."""
    today = today_for(user.timezone)
    rest = rest_days_for(db, user.tenant_id)
    rows = db.execute(
        text("""
            select u.id, u.full_name, u.member_code, tr.full_name as coach_name, ms.current_streak, ms.longest_streak,
                   ms.last_qualified_on, ms.start_on, ms.freezes, ms.freeze_progress, ms.recent, ms.keep_by, ms.freeze_from,
                   (select count(*) from attendance_sessions a where a.user_id = u.id and a.session_date > :d30) as visits_30d,
                   (select max(session_date) from attendance_sessions a where a.user_id = u.id) as last_visit
            from users u
            left join member_streaks ms on ms.user_id = u.id
            left join coach_assignments ca on ca.member_id = u.id
            left join users tr on tr.id = ca.trainer_id
            where u.tenant_id = :t and u.role = 'member' and u.active
        """),
        {"t": user.tenant_id, "d30": today - timedelta(days=30)},
    ).mappings().all()
    out = []
    for r in rows:
        st = streak_state(Streak.from_row(dict(r)), today, rest)
        out.append({
            "id": r["id"], "full_name": r["full_name"], "member_code": r["member_code"], "coach_name": r["coach_name"],
            "current": st["current"], "status": st["status"], "keep_by": st["keep_by"],
            "longest": st["longest"], "freezes": st["freezes"], "last_counted": r["last_qualified_on"],
            "visits_30d": r["visits_30d"], "last_visit": r["last_visit"],
        })
    out.sort(key=lambda x: (-x["current"], -x["visits_30d"], x["full_name"]))
    counts = {k: sum(1 for x in out if x["status"] == k) for k in ("done", "resting", "frozen", "due", "none")}
    return {"rest_days": rest, "counts": counts, "members": out}
