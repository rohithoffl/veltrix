from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import GeoIn, check_at_gym, require_at_gym, today_local
from ..config import settings
from ..db import get_db
from ..security import current_user

router = APIRouter(prefix="/attendance", tags=["attendance"])


class PingIn(GeoIn):
    seconds: int = Field(60, ge=1, le=600)


class WorkoutIn(BaseModel):
    kind: Literal["strength", "cardio", "hiit", "other"]
    minutes: int = Field(..., ge=1, le=300)


def _session(db, user_id: str, day):
    return db.execute(
        text("select * from attendance_sessions where user_id = :u and session_date = :d"),
        {"u": user_id, "d": day},
    ).mappings().first()


def evaluate_streak(db, tenant_id: str, user_id: str, day) -> None:
    """
    A day counts toward the streak once all three conditions hold:
    1. Inside the geofence with app time of at least 15 minutes
    2. At least 4 workouts logged, or at least 30 minutes of cardio or HIIT
    The streak only counts once per day.
    """
    s = db.execute(
        text("""
            select id, app_seconds, qualified from attendance_sessions
            where user_id = :u and session_date = :d for update
        """),
        {"u": user_id, "d": day},
    ).mappings().first()
    if s is None or s["qualified"]:
        return

    workouts = db.execute(
        text("select count(*) from workout_logs where user_id = :u and session_date = :d"),
        {"u": user_id, "d": day},
    ).scalar()
    cardio = db.execute(
        text("""
            select coalesce(sum(minutes), 0) from workout_logs
            where user_id = :u and session_date = :d and kind in ('cardio', 'hiit')
        """),
        {"u": user_id, "d": day},
    ).scalar()

    enough_time = s["app_seconds"] >= settings.streak_min_app_seconds
    enough_work = workouts >= settings.streak_min_workouts or cardio >= settings.streak_min_cardio_minutes
    if not (enough_time and enough_work):
        return

    db.execute(text("update attendance_sessions set qualified = true where id = :id"), {"id": s["id"]})

    streak = db.execute(
        text("""
            select current_streak, longest_streak, last_qualified_on
            from member_streaks where user_id = :u for update
        """),
        {"u": user_id},
    ).mappings().first()

    if streak is None:
        db.execute(
            text("""
                insert into member_streaks (user_id, tenant_id, current_streak, longest_streak, last_qualified_on)
                values (:u, :t, 1, 1, :d)
            """),
            {"u": user_id, "t": tenant_id, "d": day},
        )
        return

    if streak["last_qualified_on"] == day - timedelta(days=1):
        current = streak["current_streak"] + 1
    else:
        current = 1
    longest = max(streak["longest_streak"], current)
    db.execute(
        text("""
            update member_streaks
            set current_streak = :c, longest_streak = :l, last_qualified_on = :d
            where user_id = :u
        """),
        {"c": current, "l": longest, "d": day, "u": user_id},
    )


def _status(db, user_id: str, day) -> dict:
    s = _session(db, user_id, day)
    workouts = db.execute(
        text("select count(*) from workout_logs where user_id = :u and session_date = :d"),
        {"u": user_id, "d": day},
    ).scalar()
    cardio = db.execute(
        text("""
            select coalesce(sum(minutes), 0) from workout_logs
            where user_id = :u and session_date = :d and kind in ('cardio', 'hiit')
        """),
        {"u": user_id, "d": day},
    ).scalar()
    streak = db.execute(
        text("select current_streak, longest_streak, last_qualified_on from member_streaks where user_id = :u"),
        {"u": user_id},
    ).mappings().first()

    # The streak shows as 0 once a full day has been missed.
    effective_streak = 0
    if streak and streak["last_qualified_on"] and streak["last_qualified_on"] >= day - timedelta(days=1):
        effective_streak = streak["current_streak"]

    return {
        "checked_in": bool(s and s["left_at"] is None),
        "app_minutes": (s["app_seconds"] // 60) if s else 0,
        "workouts_today": workouts,
        "cardio_minutes_today": int(cardio),
        "qualified_today": bool(s and s["qualified"]),
        "requirements": {
            "app_minutes": settings.streak_min_app_seconds // 60,
            "workouts": settings.streak_min_workouts,
            "cardio_minutes": settings.streak_min_cardio_minutes,
        },
        "current_streak": effective_streak,
        "longest_streak": streak["longest_streak"] if streak else 0,
    }


@router.post("/checkin")
def check_in(body: GeoIn, user: dict = Depends(current_user), db=Depends(get_db)):
    require_at_gym(db, user["tenant_id"], body.latitude, body.longitude)
    day = today_local()
    s = _session(db, user["id"], day)
    if s is None:
        db.execute(
            text("insert into attendance_sessions (tenant_id, user_id, session_date) values (:t, :u, :d)"),
            {"t": user["tenant_id"], "u": user["id"], "d": day},
        )
    else:
        db.execute(
            text("update attendance_sessions set left_at = null, last_seen_at = now() where id = :id"),
            {"id": s["id"]},
        )
    db.commit()
    return _status(db, user["id"], day)


@router.post("/ping")
def ping(body: PingIn, user: dict = Depends(current_user), db=Depends(get_db)):
    """
    Called by the browser about once a minute while the app is open and the member is checked in.
    Time only counts while the member is inside the geofence. Leaving the geofence closes the session.
    """
    day = today_local()
    s = _session(db, user["id"], day)
    if s is None or s["left_at"] is not None:
        raise HTTPException(409, "You are not checked in at the gym")

    inside, _ = check_at_gym(db, user["tenant_id"], body.latitude, body.longitude)
    if not inside:
        db.execute(text("update attendance_sessions set left_at = now() where id = :id"), {"id": s["id"]})
        db.commit()
        return _status(db, user["id"], day)

    credit = min(body.seconds, settings.ping_cap_seconds)
    db.execute(
        text("""
            update attendance_sessions
            set app_seconds = app_seconds + :a, last_seen_at = now()
            where id = :id
        """),
        {"a": credit, "id": s["id"]},
    )
    evaluate_streak(db, user["tenant_id"], user["id"], day)
    db.commit()
    return _status(db, user["id"], day)


@router.post("/workouts")
def log_workout(body: WorkoutIn, user: dict = Depends(current_user), db=Depends(get_db)):
    day = today_local()
    s = _session(db, user["id"], day)
    if s is None or s["left_at"] is not None:
        raise HTTPException(409, "Check in at the gym before logging workouts")

    db.execute(
        text("""
            insert into workout_logs (tenant_id, user_id, session_date, kind, minutes)
            values (:t, :u, :d, :k, :m)
        """),
        {"t": user["tenant_id"], "u": user["id"], "d": day, "k": body.kind, "m": body.minutes},
    )
    evaluate_streak(db, user["tenant_id"], user["id"], day)
    db.commit()
    return _status(db, user["id"], day)


@router.get("/me")
def my_attendance(user: dict = Depends(current_user), db=Depends(get_db)):
    return _status(db, user["id"], today_local())
