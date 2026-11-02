"""Badges and owner-set rewards. Everything here is safe to call repeatedly: awards are inserted once."""
from datetime import date

from sqlalchemy import text

from .levels import add_xp, level_for, xp_of
from .streaks import Streak

# key: (name, how to earn it, kind, threshold)
BADGES = {
    "first_visit": ("First step", "Checked in for the first time", "visits", 1),
    "visits_10": ("Regular", "10 visits", "visits", 10),
    "visits_50": ("Committed", "50 visits", "visits", 50),
    "visits_100": ("Centurion", "100 visits", "visits", 100),
    "visits_250": ("Gym legend", "250 visits", "visits", 250),
    "streak_7": ("One week strong", "A 7-day streak", "streak", 7),
    "streak_30": ("Habit formed", "A 30-day streak", "streak", 30),
    "streak_90": ("Unstoppable", "A 90-day streak", "streak", 90),
    "streak_100": ("Triple digits", "A 100-day streak", "streak", 100),
    "streak_180": ("Iron will", "A 180-day streak", "streak", 180),
    "early_bird": ("Early bird", "5 visits before 7 am", "early", 5),
    "night_owl": ("Night owl", "5 visits after 8 pm", "late", 5),
    "comeback": ("Comeback", "Back after 2 weeks or more away", "comeback", 1),
    "freeze_saved": ("Saved by a freeze", "A streak freeze kept your streak alive", "special", 1),
    "checkins_4": ("Accountable", "A weekly check-in 4 weeks in a row", "checkins", 4),
}

DEFAULT_REWARD = ("90-day streak", "streak", 90, "store_item", "Any one item from the gym store, free")


def add_default_rewards(db, tenant_id: str) -> None:
    name, kind, threshold, gift, gift_text = DEFAULT_REWARD
    db.execute(text("""insert into rewards (tenant_id, name, kind, threshold, gift, gift_text)
                       values (:t, :n, :k, :th, :g, :gt)"""),
               {"t": tenant_id, "n": name, "k": kind, "th": threshold, "g": gift, "gt": gift_text})


def _stats(db, user_id: str, timezone: str) -> dict:
    row = db.execute(text("""
        select
          (select count(*) from attendance_sessions where user_id = :u) as visits,
          (select count(*) from attendance_sessions where user_id = :u
             and extract(hour from entered_at at time zone :tz) < 7) as early,
          (select count(*) from attendance_sessions where user_id = :u
             and extract(hour from entered_at at time zone :tz) >= 20) as late,
          (select count(*) from (
             select session_date - lag(session_date) over (order by session_date) as gap
             from attendance_sessions where user_id = :u) g where g.gap >= 14) as comeback,
          (select coalesce(max(run), 0) from (
             select count(*) as run from (
               select week_of - (row_number() over (order by week_of) * 7)::int as grp from checkins where user_id = :u
             ) w group by grp) r) as checkins,
          coalesce((select longest_streak from member_streaks where user_id = :u), 0) as streak
    """), {"u": user_id, "tz": timezone}).mappings().first()
    return dict(row)


def award_badges(db, tenant_id: str, user_id: str, timezone: str, extra: tuple[str, ...] = ()) -> list[str]:
    """Inserts any badge the member now qualifies for. Returns the keys earned just now."""
    st = _stats(db, user_id, timezone)
    due = [k for k, (_, _, kind, th) in BADGES.items() if kind in st and st[kind] >= th] + list(extra)
    if not due:
        return []
    rows = db.execute(text("""
        insert into member_badges (user_id, tenant_id, badge)
        select :u, :t, b from unnest(cast(:b as text[])) b
        on conflict do nothing returning badge
    """), {"u": user_id, "t": tenant_id, "b": due}).all()
    new = [r[0] for r in rows]
    for b in new:
        add_xp(db, tenant_id, user_id, "badge", b)
    return new


def award_rewards(db, tenant_id: str, user_id: str, today: date) -> int:
    """Marks owner-set rewards the member has just reached. A streak reward can be earned once per streak."""
    s = db.execute(text("select current_streak, start_on from member_streaks where user_id = :u"), {"u": user_id}).mappings().first()
    visits = db.execute(text("select count(*) from attendance_sessions where user_id = :u"), {"u": user_id}).scalar()
    n = 0
    for r in db.execute(text("select id, kind, threshold from rewards where tenant_id = :t and active"), {"t": tenant_id}).mappings():
        if r["kind"] == "streak" and s and s["current_streak"] >= r["threshold"]:
            cycle = f"streak:{s['start_on']}"
        elif r["kind"] == "visits" and visits >= r["threshold"]:
            cycle = "once"
        else:
            continue
        n += db.execute(text("""
            insert into member_rewards (tenant_id, user_id, reward_id, cycle, earned_on)
            values (:t, :u, :r, :c, :d) on conflict do nothing
        """), {"t": tenant_id, "u": user_id, "r": r["id"], "c": cycle, "d": today}).rowcount
    return n


def achievements(db, tenant_id: str, user_id: str, timezone: str, today: date, rest: int) -> dict:
    """Everything the member has earned and is working towards: streak, freezes, badges, rewards."""
    from .streaks import streak_state

    row = db.execute(text("select * from member_streaks where user_id = :u"), {"u": user_id}).mappings().first()
    streak = streak_state(Streak.from_row(dict(row) if row else None), today, rest)
    st = _stats(db, user_id, timezone)
    earned = dict(db.execute(text("select badge, earned_at from member_badges where user_id = :u"), {"u": user_id}).all())
    badges = []
    for key, (name, how, kind, th) in BADGES.items():
        progress = min(st.get(kind, 0), th) if kind in st else None
        badges.append({"key": key, "name": name, "how": how, "earned_at": earned.get(key),
                       "progress": progress, "target": th if kind in st else None})
    rewards = []
    for r in db.execute(text("""
        select id, name, kind, threshold, gift, gift_text from rewards
        where tenant_id = :t and active order by threshold
    """), {"t": tenant_id}).mappings():
        have = streak["current"] if r["kind"] == "streak" else st["visits"]
        rewards.append({**dict(r), "progress": min(have, r["threshold"])})
    mine = db.execute(text("""
        select mr.id, mr.status, mr.earned_on, mr.given_at, mr.item_name, r.name, r.gift, r.gift_text
        from member_rewards mr join rewards r on r.id = mr.reward_id
        where mr.user_id = :u order by mr.earned_on desc
    """), {"u": user_id}).mappings().all()
    return {"streak": streak, "visits": st["visits"], "level": level_for(xp_of(db, user_id)),
            "badges": badges, "rewards": rewards,
            "earned_rewards": [dict(m) for m in mine]}
