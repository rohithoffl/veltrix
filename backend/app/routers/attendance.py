"""
Member check-in, app-time heartbeats, workout logs and the daily streak.

App time is measured by the server: each ping credits the real time since the previous ping (capped),
so sending pings faster or claiming more seconds does not add time. Logged workout minutes can't add
up to more than the time since check-in.
"""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import GeoIn, check_at_gym, require_at_gym, today_for
from ..config import settings
from ..db import get_db
from ..security import AdminUser, AnyUser, User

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
    streak = db.execute(
        text("select current_streak, longest_streak, last_qualified_on from member_streaks where user_id = :u for update"),
        {"u": user_id},
    ).mappings().first()
    if streak is None:
        db.execute(
            text("""insert into member_streaks (user_id, tenant_id, current_streak, longest_streak, last_qualified_on)
                    values (:u, :t, 1, 1, :d)"""),
            {"u": user_id, "t": tenant_id, "d": day},
        )
        return
    current = streak["current_streak"] + 1 if streak["last_qualified_on"] == day - timedelta(days=1) else 1
    db.execute(
        text("""update member_streaks set current_streak = :c, longest_streak = :l, last_qualified_on = :d
                where user_id = :u"""),
        {"c": current, "l": max(streak["longest_streak"], current), "d": day, "u": user_id},
    )


def status_for(db, user_id: str, day) -> dict:
    s = _session(db, user_id, day)
    w = _work_today(db, user_id, day)
    streak = db.execute(
        text("select current_streak, longest_streak, last_qualified_on from member_streaks where user_id = :u"),
        {"u": user_id},
    ).mappings().first()
    effective = 0
    if streak and streak["last_qualified_on"] and streak["last_qualified_on"] >= day - timedelta(days=1):
        effective = streak["current_streak"]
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
        "current_streak": effective,
        "longest_streak": streak["longest_streak"] if streak else 0,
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
def attendance_for_day(day: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), user: User = AdminUser, db=Depends(get_db)):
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
