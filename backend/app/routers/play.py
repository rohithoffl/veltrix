"""
Levels, personal records, monthly challenges, the leaderboard (in the app and on a gym TV) and the
trainer scorecard.

Privacy: members appear on leaderboards and the TV by first name only, and can hide themselves
(Account → Leaderboard). Staff screens show full names.
"""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text

from ..common import audit, parse_uuid, require_user, today_for
from ..db import get_db
from ..security import AdminUser, AnyUser, MemberUser, StaffUser, User
from ..services.gamification import BADGES
from ..services.levels import EXERCISES, LEVELS, check_challenges, level_for, public_name, record_pr, records_for, xp_by_user
from ..services.streaks import Streak, streak_state

router = APIRouter(tags=["play"])


class RecordIn(BaseModel):
    exercise: str = Field(..., max_length=20)
    value: float = Field(..., gt=0, le=10000)
    reps: int | None = Field(None, ge=1, le=100)
    recorded_on: date | None = None
    notes: str = Field("", max_length=300)

    @model_validator(mode="after")
    def _known(self):
        if self.exercise not in EXERCISES:
            raise ValueError("Unknown exercise")
        return self


class ChallengeIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    kind: Literal["visits", "counted_days"]
    target: int = Field(..., ge=1, le=31)
    starts_on: date
    ends_on: date
    reward_text: str = Field("", max_length=160)
    active: bool = True

    @model_validator(mode="after")
    def _dates(self):
        if self.ends_on < self.starts_on:
            raise ValueError("The challenge must end on or after its start")
        if (self.ends_on - self.starts_on).days > 62:
            raise ValueError("A challenge can run for at most 2 months")
        return self


class PrefsIn(BaseModel):
    leaderboard: Literal["first_name", "hidden"]


def _month(today: date) -> tuple[date, date]:
    start = today.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start, nxt - timedelta(days=1)


# ---------------------------------------------------------------- levels and preferences

@router.get("/levels")
def levels(user: User = AnyUser):
    return [{"level": i + 1, "name": n, "xp": xp} for i, (n, xp) in enumerate(LEVELS)]


@router.get("/me/preferences")
def my_prefs(user: User = MemberUser, db=Depends(get_db)):
    return {"leaderboard": db.execute(text("select leaderboard from users where id = :u"), {"u": user.id}).scalar()}


@router.put("/me/preferences")
def save_prefs(body: PrefsIn, user: User = MemberUser, db=Depends(get_db)):
    db.execute(text("update users set leaderboard = :l where id = :u"), {"l": body.leaderboard, "u": user.id})
    db.commit()
    return {"leaderboard": body.leaderboard}


@router.get("/levels/members")
def member_levels(user: User = StaffUser, db=Depends(get_db)):
    """Level for every member, for staff lists (one call instead of one per row)."""
    return {uid: level_for(xp) for uid, xp in xp_by_user(db, user.tenant_id).items()}


# ---------------------------------------------------------------- personal records

@router.get("/records/exercises")
def exercises(user: User = AnyUser):
    return [{"key": k, "label": v[0], "unit": v[1], "higher_is_better": v[2]} for k, v in EXERCISES.items()]


def _save_record(db, user: User, member_id: str, body: RecordIn) -> dict:
    today = today_for(user.timezone)
    on = body.recorded_on or today
    if on > today:
        raise HTTPException(422, "The date can't be in the future")
    res = record_pr(db, user.tenant_id, member_id, body.exercise, body.value, body.reps, on, body.notes.strip(), user.id)
    db.commit()
    return res


@router.get("/me/records")
def my_records(user: User = MemberUser, db=Depends(get_db)):
    return records_for(db, user.id)


@router.post("/me/records", status_code=201)
def add_my_record(body: RecordIn, user: User = MemberUser, db=Depends(get_db)):
    return _save_record(db, user, user.id, body)


@router.get("/members/{member_id}/records")
def member_records(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    return records_for(db, mid)


@router.post("/members/{member_id}/records", status_code=201)
def add_member_record(member_id: str, body: RecordIn, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    return _save_record(db, user, mid, body)


@router.delete("/records/{record_id}")
def delete_record(record_id: str, user: User = AnyUser, db=Depends(get_db)):
    """Members can remove their own mistakes; staff can remove any in their gym."""
    rid = parse_uuid(record_id)
    row = db.execute(text("select user_id, exercise from personal_records where id = :r and tenant_id = :t"),
                     {"r": rid, "t": user.tenant_id}).mappings().first()
    if row is None or (user.role == "member" and str(row["user_id"]) != user.id):
        raise HTTPException(404, "Record not found")
    db.execute(text("delete from personal_records where id = :r"), {"r": rid})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- challenges

def _challenges_with_progress(db, tenant_id: str, today: date, member_id: str | None) -> list[dict]:
    rows = db.execute(text("""
        select c.*, (select count(*) from challenge_completions cc where cc.challenge_id = c.id) as completed
        from challenges c where c.tenant_id = :t and c.active and :d between c.starts_on and c.ends_on
        order by c.ends_on
    """), {"t": tenant_id, "d": today}).mappings().all()
    out = []
    for c in rows:
        item = {k: c[k] for k in ("id", "name", "kind", "target", "starts_on", "ends_on", "reward_text", "completed")}
        item["days_left"] = (c["ends_on"] - today).days
        if member_id:
            cond = "and qualified" if c["kind"] == "counted_days" else ""
            item["progress"] = db.execute(text(f"""
                select count(*) from attendance_sessions where user_id = :u and session_date between :s and :e {cond}
            """), {"u": member_id, "s": c["starts_on"], "e": c["ends_on"]}).scalar()
            item["done"] = db.execute(text("select exists(select 1 from challenge_completions where challenge_id = :c and user_id = :u)"),
                                      {"c": c["id"], "u": member_id}).scalar()
        out.append(item)
    return out


@router.get("/challenges/current")
def current_challenges(user: User = AnyUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    if user.role == "member":
        check_challenges(db, user.tenant_id, user.id, today)
        db.commit()
    return _challenges_with_progress(db, user.tenant_id, today, user.id if user.role == "member" else None)


@router.get("/gym/challenges")
def list_challenges(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(text("""
        select c.*, (select count(*) from challenge_completions cc where cc.challenge_id = c.id) as completed
        from challenges c where c.tenant_id = :t order by c.starts_on desc limit 50
    """), {"t": user.tenant_id}).mappings().all()
    return [dict(r) for r in rows]


@router.post("/gym/challenges", status_code=201)
def create_challenge(body: ChallengeIn, user: User = AdminUser, db=Depends(get_db)):
    cid = db.execute(text("""
        insert into challenges (tenant_id, name, kind, target, starts_on, ends_on, reward_text, active)
        values (:t, :name, :kind, :target, :starts_on, :ends_on, :reward_text, :active) returning id
    """), {**body.model_dump(), "t": user.tenant_id}).scalar()
    audit(db, user.tenant_id, user.id, "challenge.created", str(cid), body.model_dump(mode="json"))
    db.commit()
    return {"id": str(cid)}


@router.put("/gym/challenges/{challenge_id}")
def update_challenge(challenge_id: str, body: ChallengeIn, user: User = AdminUser, db=Depends(get_db)):
    found = db.execute(text("""
        update challenges set name = :name, kind = :kind, target = :target, starts_on = :starts_on, ends_on = :ends_on,
          reward_text = :reward_text, active = :active where id = :id and tenant_id = :t returning id
    """), {**body.model_dump(), "id": parse_uuid(challenge_id), "t": user.tenant_id}).first()
    if found is None:
        raise HTTPException(404, "Challenge not found")
    db.commit()
    return {"ok": True}


@router.delete("/gym/challenges/{challenge_id}")
def delete_challenge(challenge_id: str, user: User = AdminUser, db=Depends(get_db)):
    cid = parse_uuid(challenge_id)
    gone = db.execute(text("delete from challenges where id = :i and tenant_id = :t returning id"), {"i": cid, "t": user.tenant_id}).first()
    if gone is None:
        raise HTTPException(404, "Challenge not found")
    audit(db, user.tenant_id, user.id, "challenge.deleted", cid)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- leaderboard and TV

Metric = Literal["counted_days", "visits", "xp"]


def _board(db, user: User, metric: str, start: date, end: date, public: bool, limit: int) -> list[dict]:
    if metric == "xp":
        score = "(select coalesce(sum(points), 0) from xp_events x where x.user_id = u.id and (x.created_at at time zone :tz)::date between :s and :e)"
    else:
        cond = "and a.qualified" if metric == "counted_days" else ""
        score = f"(select count(*) from attendance_sessions a where a.user_id = u.id and a.session_date between :s and :e {cond})"
    hide = "and u.leaderboard <> 'hidden'" if public else ""
    rows = db.execute(text(f"""
        select * from (
          select u.id, u.full_name, u.member_code, u.leaderboard, {score} as score
          from users u where u.tenant_id = :t and u.role = 'member' and u.active {hide}
        ) x where x.score > 0 order by x.score desc, x.full_name limit :lim
    """), {"t": user.tenant_id, "tz": user.timezone, "s": start, "e": end, "lim": limit}).mappings().all()
    xp = xp_by_user(db, user.tenant_id)
    out, rank, prev = [], 0, None
    for i, r in enumerate(rows):
        if r["score"] != prev:
            rank, prev = i + 1, r["score"]
        out.append({"rank": rank, "id": str(r["id"]) if not public or str(r["id"]) == user.id else None,
                    "name": public_name(r["full_name"], r["leaderboard"]) if public else r["full_name"],
                    "member_code": None if public else r["member_code"], "score": int(r["score"]),
                    "level": level_for(xp.get(str(r["id"]), 0))["name"], "me": str(r["id"]) == user.id})
    return out


@router.get("/leaderboard")
def leaderboard(metric: Metric = "counted_days", period: Literal["month", "30d"] = "month", user: User = AnyUser,
                db=Depends(get_db)):
    """This month's (or the last 30 days') ranking. Members see first names only; hidden members are left out."""
    today = today_for(user.timezone)
    start, end = _month(today) if period == "month" else (today - timedelta(days=29), today)
    public = user.role == "member"
    rows = _board(db, user, metric, start, end, public, 50)
    me = None
    if user.role == "member" and not any(r["me"] for r in rows):
        hidden = db.execute(text("select leaderboard from users where id = :u"), {"u": user.id}).scalar() == "hidden"
        me = {"hidden": hidden}
    label = start.strftime("%B %Y") if period == "month" else "the last 30 days"
    return {"metric": metric, "period": period, "label": label, "from": start, "to": end, "rows": rows, "me": me}


@router.get("/tv")
def tv(user: User = StaffUser, db=Depends(get_db)):
    """Everything for the gym TV screen. First names only, hidden members left out."""
    today = today_for(user.timezone)
    start, end = _month(today)
    if today.day < 8:  # early in the month the monthly board is nearly empty; show the last 30 days instead
        start, end = today - timedelta(days=29), today
    rest = db.execute(text("select streak_rest_days from tenants where id = :t"), {"t": user.tenant_id}).scalar() or 0
    streak_rows = db.execute(text("""
        select u.id, u.full_name, u.leaderboard, ms.* from member_streaks ms join users u on u.id = ms.user_id
        where ms.tenant_id = :t and u.active and u.leaderboard <> 'hidden' and ms.current_streak > 0 and ms.keep_by >= :d
        order by ms.current_streak desc limit 10
    """), {"t": user.tenant_id, "d": today}).mappings().all()
    streaks = []
    for r in streak_rows:
        st = streak_state(Streak.from_row(dict(r)), today, rest)
        if st["current"] > 0:
            streaks.append({"name": public_name(r["full_name"], r["leaderboard"]), "days": st["current"]})
    badges = db.execute(text("""
        select u.full_name, u.leaderboard, b.badge, b.earned_at from member_badges b join users u on u.id = b.user_id
        where b.tenant_id = :t and u.active and u.leaderboard <> 'hidden' and b.earned_at > now() - interval '7 days'
        order by b.earned_at desc limit 12
    """), {"t": user.tenant_id}).mappings().all()
    records = db.execute(text("""
        select u.full_name, u.leaderboard, p.exercise, p.value, p.recorded_on from personal_records p join users u on u.id = p.user_id
        where p.tenant_id = :t and p.is_best and u.active and u.leaderboard <> 'hidden' and p.recorded_on > :d - 14
        order by p.recorded_on desc, p.created_at desc limit 8
    """), {"t": user.tenant_id, "d": today}).mappings().all()
    counts = db.execute(text("""
        select count(*) filter (where session_date = :d) as today, count(*) filter (where session_date = :d and left_at is null) as inside
        from attendance_sessions where tenant_id = :t and session_date = :d
    """), {"t": user.tenant_id, "d": today}).mappings().first()
    gym = db.execute(text("select name from tenants where id = :t"), {"t": user.tenant_id}).scalar()
    return {
        "gym": gym, "board_label": start.strftime("%B") if start.day == 1 else "the last 30 days", "today": today, **dict(counts),
        "challenges": _challenges_with_progress(db, user.tenant_id, today, None),
        "board": _board(db, user, "counted_days", start, end, True, 10),
        "streaks": streaks,
        "badges": [{"name": public_name(b["full_name"], b["leaderboard"]), "badge": BADGES.get(b["badge"], (b["badge"],))[0]} for b in badges],
        "records": [{"name": public_name(r["full_name"], r["leaderboard"]), "exercise": EXERCISES[r["exercise"]][0],
                     "unit": EXERCISES[r["exercise"]][1], "value": float(r["value"])} for r in records],
    }


# ---------------------------------------------------------------- trainer scorecard

@router.get("/coach/scorecard")
def scorecard(week: date | None = None, user: User = StaffUser, db=Depends(get_db)):
    """
    One week (Monday to Sunday) per staff member: how fast they answer messages, check-ins answered, plans
    reviewed, PT sessions, and how their clients are doing. Trainers see their own; owners see everyone.
    """
    today = today_for(user.timezone)
    ws = (week or today) - timedelta(days=(week or today).weekday())
    we = ws + timedelta(days=7)
    p = {"t": user.tenant_id, "tz": user.timezone, "ws": ws, "we": we, "today": today}
    staff = db.execute(text(f"""
        select id, full_name, role from users where tenant_id = :t and role in ('admin', 'trainer') and active
        {"and id = :me" if user.role == "trainer" else ""} order by role desc, full_name
    """), {**p, "me": user.id}).mappings().all()

    replies = {str(r["replier"]): r for r in db.execute(text("""
        with mm as (
          select m.created_at, r.created_at as replied_at, r.sender_id as replier
          from messages m
          left join lateral (
            select c.created_at, c.sender_id from messages c
            where c.member_id = m.member_id and c.sender_kind = 'coach' and c.created_at > m.created_at
            order by c.created_at limit 1
          ) r on true
          where m.tenant_id = :t and m.sender_kind = 'member'
            and (m.created_at at time zone :tz)::date >= :ws and (m.created_at at time zone :tz)::date < :we
        )
        select replier, count(*) as answered, avg(extract(epoch from replied_at - created_at) / 60) as avg_minutes
        from mm where replier is not null group by replier
    """), p).mappings().all()}

    out = []
    for s in staff:
        sp = {**p, "s": s["id"]}
        row = db.execute(text("""
            with mine as (select member_id from coach_assignments where trainer_id = :s)
            select
              (select count(*) from mine) as clients,
              (select count(*) from member_streaks ms join mine on mine.member_id = ms.user_id
                 where ms.current_streak > 0 and ms.keep_by >= :today) as streaks_alive,
              (select count(distinct a.user_id) from attendance_sessions a join mine on mine.member_id = a.user_id
                 where a.session_date >= :ws and a.session_date < :we) as clients_trained,
              (select count(*) from checkins c where c.replied_by = :s
                 and (c.replied_at at time zone :tz)::date >= :ws and (c.replied_at at time zone :tz)::date < :we) as checkins_answered,
              (select count(*) from checkins c join mine on mine.member_id = c.user_id
                 where (c.created_at at time zone :tz)::date >= :ws and (c.created_at at time zone :tz)::date < :we) as checkins_received,
              (select count(*) from coaching_plans cp where cp.sent_by = :s
                 and (cp.sent_at at time zone :tz)::date >= :ws and (cp.sent_at at time zone :tz)::date < :we) as plans_sent,
              (select count(*) from pt_logs l where l.trainer_id = :s
                 and (l.session_date at time zone :tz)::date >= :ws and (l.session_date at time zone :tz)::date < :we) as pt_sessions,
              (select count(*) from personal_records pr where pr.recorded_by = :s and pr.is_best
                 and pr.recorded_on >= :ws and pr.recorded_on < :we) as records_logged,
              (select count(*) from audit_log al where al.tenant_id = :t and al.actor_id = :s and al.action = 'member.created'
                 and (al.created_at at time zone :tz)::date >= :ws and (al.created_at at time zone :tz)::date < :we) as clients_onboarded
        """), sp).mappings().first()
        r = replies.get(str(s["id"]))
        out.append({"id": str(s["id"]), "full_name": s["full_name"], "role": s["role"], **dict(row),
                    "messages_answered": r["answered"] if r else 0,
                    "avg_reply_minutes": round(float(r["avg_minutes"])) if r and r["avg_minutes"] is not None else None})
    return {"week_of": ws, "week_end": we - timedelta(days=1), "staff": out}
