"""XP, levels, personal records and monthly challenges."""
from datetime import date

from sqlalchemy import text

POINTS = {"visit": 10, "counted_day": 15, "checkin": 20, "record": 25, "renewal": 50, "badge": 30, "challenge": 100}

# (name, XP needed)
LEVELS = [("Rookie", 0), ("Regular", 300), ("Grinder", 1000), ("Beast", 2500), ("Legend", 5000)]


def level_for(xp: int) -> dict:
    idx = max(i for i, (_, need) in enumerate(LEVELS) if xp >= need)
    name, need = LEVELS[idx]
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    return {"level": idx + 1, "name": name, "xp": xp, "floor": need,
            "next_name": nxt[0] if nxt else None, "next_at": nxt[1] if nxt else None}


def add_xp(db, tenant_id: str, user_id: str, kind: str, ref: str) -> bool:
    """Credits XP once per (kind, ref). Returns True if it was new."""
    return bool(db.execute(text("""
        insert into xp_events (tenant_id, user_id, kind, ref, points) values (:t, :u, :k, :r, :p)
        on conflict do nothing
    """), {"t": tenant_id, "u": user_id, "k": kind, "r": str(ref), "p": POINTS[kind]}).rowcount)


def xp_of(db, user_id: str) -> int:
    return int(db.execute(text("select coalesce(sum(points), 0) from xp_events where user_id = :u"), {"u": user_id}).scalar())


def xp_by_user(db, tenant_id: str) -> dict[str, int]:
    rows = db.execute(text("select user_id, sum(points) from xp_events where tenant_id = :t group by user_id"), {"t": tenant_id}).all()
    return {str(u): int(p) for u, p in rows}


# ---------------------------------------------------------------- personal records
# key: (label, unit, higher is better)
EXERCISES = {
    "squat": ("Back squat", "kg", True),
    "bench": ("Bench press", "kg", True),
    "deadlift": ("Deadlift", "kg", True),
    "overhead": ("Overhead press", "kg", True),
    "pullups": ("Pull-ups in one set", "reps", True),
    "pushups": ("Push-ups in one set", "reps", True),
    "plank": ("Plank", "seconds", True),
    "run_1k": ("1 km run", "seconds", False),
    "run_5k": ("5 km run", "seconds", False),
}


def record_pr(db, tenant_id: str, user_id: str, exercise: str, value: float, reps: int | None, on: date,
              notes: str, by: str) -> dict:
    """Saves a result and tells whether it beats the member's previous best for that exercise."""
    higher = EXERCISES[exercise][2]
    prev = db.execute(text(f"""
        select {'max' if higher else 'min'}(value) from personal_records where user_id = :u and exercise = :e
    """), {"u": user_id, "e": exercise}).scalar()
    best = prev is None or (value > float(prev) if higher else value < float(prev))
    rid = db.execute(text("""
        insert into personal_records (tenant_id, user_id, exercise, value, reps, recorded_on, is_best, notes, recorded_by)
        values (:t, :u, :e, :v, :r, :d, :b, :n, :by) returning id
    """), {"t": tenant_id, "u": user_id, "e": exercise, "v": value, "r": reps, "d": on, "b": best, "n": notes, "by": by}).scalar()
    if best:
        add_xp(db, tenant_id, user_id, "record", str(rid))
    return {"id": str(rid), "is_best": best, "previous_best": float(prev) if prev is not None else None}


def records_for(db, user_id: str) -> list[dict]:
    rows = db.execute(text("""
        select p.id, p.exercise, p.value, p.reps, p.recorded_on, p.is_best, p.notes, s.full_name as recorded_by_name
        from personal_records p left join users s on s.id = p.recorded_by
        where p.user_id = :u order by p.recorded_on desc, p.created_at desc limit 200
    """), {"u": user_id}).mappings().all()
    out = {}
    for r in rows:
        e = out.setdefault(r["exercise"], {"exercise": r["exercise"], "label": EXERCISES[r["exercise"]][0],
                                           "unit": EXERCISES[r["exercise"]][1], "higher_is_better": EXERCISES[r["exercise"]][2],
                                           "best": None, "history": []})
        item = {"id": str(r["id"]), "value": float(r["value"]), "reps": r["reps"], "recorded_on": r["recorded_on"].isoformat(),
                "is_best": r["is_best"], "notes": r["notes"], "recorded_by_name": r["recorded_by_name"]}
        e["history"].append(item)
        better = e["best"] is None or (item["value"] > e["best"]["value"] if e["higher_is_better"] else item["value"] < e["best"]["value"])
        if better:
            e["best"] = item
    return list(out.values())


# ---------------------------------------------------------------- challenges
def _progress_sql(kind: str) -> str:
    cond = "and a.qualified" if kind == "counted_days" else ""
    return f"""select count(*) from attendance_sessions a
               where a.user_id = :u and a.session_date between :s and :e {cond}"""


def check_challenges(db, tenant_id: str, user_id: str, today: date) -> list[str]:
    """Marks any active challenge this member has just completed. Returns their names."""
    done = []
    for c in db.execute(text("""
        select id, name, kind, target, starts_on, ends_on from challenges
        where tenant_id = :t and active and :d between starts_on and ends_on
          and not exists (select 1 from challenge_completions cc where cc.challenge_id = challenges.id and cc.user_id = :u)
    """), {"t": tenant_id, "d": today, "u": user_id}).mappings().all():
        have = db.execute(text(_progress_sql(c["kind"])), {"u": user_id, "s": c["starts_on"], "e": c["ends_on"]}).scalar()
        if have >= c["target"]:
            db.execute(text("""insert into challenge_completions (challenge_id, user_id, tenant_id, completed_on)
                               values (:c, :u, :t, :d) on conflict do nothing"""),
                       {"c": c["id"], "u": user_id, "t": tenant_id, "d": today})
            add_xp(db, tenant_id, user_id, "challenge", str(c["id"]))
            done.append(c["name"])
    return done


def public_name(full_name: str, pref: str) -> str:
    return full_name.split()[0] if pref == "first_name" else "Hidden"
