"""
Facilities included in packages (steam, sauna, ...): who may use one, how many visits are left, and recording a visit.

Rules:
- A member is entitled to a facility through an ACTIVE, in-date subscription whose package includes it.
- Each package sets its own allowance: a number of visits (or unlimited) counted per package, calendar month,
  week (Mon-Sun) or day, plus an optional window ("use within N days of the first visit").
- A visit is attributed to the subscription that granted it, and counted against that subscription only.
- Visits are counted from the day recording starts, so a subscription sold before the gym began tracking
  still gets its full allowance.
"""
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import text

PERIODS = ("package", "month", "week", "day")
PERIOD_WORD = {"package": "per package", "month": "per month", "week": "per week", "day": "per day"}


def describe_allowance(count: int | None, period: str, window_days: int | None) -> str:
    """'15 visits per package, within 15 days of the first visit' / 'Unlimited'."""
    if count is None:
        base = "Unlimited"
    else:
        base = f"{count} visit{'s' if count != 1 else ''} {PERIOD_WORD[period]}"
    if window_days:
        base += f", within {window_days} day{'s' if window_days != 1 else ''} of the first visit"
    return base


def period_start(period: str, today: date, sub_start: date) -> date:
    if period == "day":
        return today
    if period == "week":
        return today - timedelta(days=today.weekday())
    if period == "month":
        return today.replace(day=1)
    return sub_start  # package


def period_end(period: str, today: date) -> date | None:
    """Last day of the current counting period (None for 'package')."""
    if period == "day":
        return today
    if period == "week":
        return today + timedelta(days=6 - today.weekday())
    if period == "month":
        nxt = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return nxt - timedelta(days=1)
    return None


def entitlements(db, tenant_id: str, member_id: str, today: date, facility_id: str | None = None) -> list[dict]:
    """
    One row per (active subscription, included facility) with the usage worked out.
    Each row: subscription_id, plan_name, facility_id, facility_name, count, period, window_days, used, remaining,
    window_ends_on, available (bool), reason ('' when available).
    """
    rows = db.execute(
        text("""
            select s.id as subscription_id, s.plan_name, s.starts_on, s.ends_on,
                   f.id as facility_id, f.name as facility_name, f.active as facility_active,
                   pf.allowance_count, pf.period, pf.window_days
            from subscriptions s
            join plan_facilities pf on pf.plan_id = s.plan_id and pf.tenant_id = s.tenant_id
            join facilities f on f.id = pf.facility_id
            where s.tenant_id = :t and s.user_id = :m and s.status = 'active'
              and s.starts_on <= :d and s.ends_on >= :d
              and (cast(:f as uuid) is null or f.id = cast(:f as uuid))
            order by f.name, s.ends_on desc
        """),
        {"t": tenant_id, "m": member_id, "d": today, "f": facility_id},
    ).mappings().all()
    out = []
    for r in rows:
        floor = period_start(r["period"], today, r["starts_on"])
        used = db.execute(
            text("""
                select count(*) from facility_visits
                where tenant_id = :t and member_id = :m and facility_id = :f and subscription_id = :s
                  and not undone and visited_on >= :from_d
            """),
            {"t": tenant_id, "m": member_id, "f": r["facility_id"], "s": r["subscription_id"], "from_d": floor},
        ).scalar()
        first = None
        window_ends = None
        if r["window_days"]:
            first = db.execute(
                text("""
                    select min(visited_on) from facility_visits
                    where tenant_id = :t and member_id = :m and facility_id = :f and subscription_id = :s and not undone
                """),
                {"t": tenant_id, "m": member_id, "f": r["facility_id"], "s": r["subscription_id"]},
            ).scalar()
            if first is not None:
                window_ends = first + timedelta(days=r["window_days"] - 1)
        count = r["allowance_count"]
        remaining = None if count is None else max(count - used, 0)
        reason = ""
        if not r["facility_active"]:
            reason = f"{r['facility_name']} is not available right now"
        elif remaining == 0:
            if r["period"] == "package":
                reason = "All the visits in this package are used"
            else:
                reason = f"No visits left {PERIOD_WORD[r['period']].replace('per ', 'this ')}"
        elif window_ends is not None and today > window_ends:
            reason = f"The {r['window_days']}-day window ended on {window_ends.isoformat()}"
        out.append({
            "subscription_id": str(r["subscription_id"]),
            "plan_name": r["plan_name"],
            "facility_id": str(r["facility_id"]),
            "facility_name": r["facility_name"],
            "count": count,
            "period": r["period"],
            "window_days": r["window_days"],
            "rule": describe_allowance(count, r["period"], r["window_days"]),
            "used": used,
            "remaining": remaining,
            "resets_on": period_end(r["period"], today).isoformat() if period_end(r["period"], today) else None,
            "window_ends_on": window_ends.isoformat() if window_ends else None,
            "package_ends_on": r["ends_on"].isoformat(),
            "available": reason == "",
            "reason": reason,
        })
    return out


def member_status(db, tenant_id: str, member_id: str, today: date) -> list[dict]:
    """
    One row per facility the member can reach today (the most generous active subscription wins), plus the last
    few visits. Facilities the member has no access to are not listed.
    """
    best: dict[str, dict] = {}
    for e in entitlements(db, tenant_id, member_id, today):
        cur = best.get(e["facility_id"])
        if cur is None or _rank(e) > _rank(cur):
            best[e["facility_id"]] = e
    return sorted(best.values(), key=lambda e: e["facility_name"].lower())


def _rank(e: dict) -> tuple:
    # An available entitlement beats an exhausted one; unlimited beats counted; then more visits left.
    return (e["available"], e["remaining"] is None, e["remaining"] or 0)


def pick_entitlement(db, tenant_id: str, member_id: str, facility_id: str, today: date) -> tuple[dict | None, str]:
    """The entitlement a visit would use, or (None, reason) when the member may not enter."""
    rows = entitlements(db, tenant_id, member_id, today, facility_id)
    if not rows:
        return None, "This member's package does not include it, or the package has ended"
    usable = [e for e in rows if e["available"]]
    if not usable:
        return None, rows[0]["reason"]
    # Use the subscription that ends first so the longer one keeps its visits for later.
    usable.sort(key=lambda e: (e["remaining"] is None, e["package_ends_on"]))
    return usable[0], ""


def record_visit(db, tenant_id: str, member_id: str, facility_id: str, today: date, recorded_by: str, note: str = "") -> dict:
    """Checks the entitlement and writes the visit in one transaction. Raises 409 when the member may not enter."""
    # Lock the member row so two staff tapping at once cannot both use the last visit.
    locked = db.execute(
        text("select id, active from users where id = :m and tenant_id = :t and role = 'member' for update"),
        {"m": member_id, "t": tenant_id},
    ).mappings().first()
    if locked is None:
        raise HTTPException(404, "Member not found")
    if not locked["active"]:
        raise HTTPException(409, "This member is inactive")
    fac = db.execute(
        text("select id, name from facilities where id = :f and tenant_id = :t"), {"f": facility_id, "t": tenant_id}
    ).mappings().first()
    if fac is None:
        raise HTTPException(404, "Facility not found")
    ent, reason = pick_entitlement(db, tenant_id, member_id, facility_id, today)
    if ent is None:
        raise HTTPException(409, reason)
    # Double-tap guard: the same member and facility within the last two minutes is almost certainly a repeat.
    dup = db.execute(
        text("""
            select 1 from facility_visits
            where tenant_id = :t and member_id = :m and facility_id = :f and not undone
              and visited_at > now() - interval '2 minutes'
        """),
        {"t": tenant_id, "m": member_id, "f": facility_id},
    ).first()
    if dup is not None:
        raise HTTPException(409, "This visit was just recorded")
    row = db.execute(
        text("""
            insert into facility_visits (tenant_id, facility_id, member_id, subscription_id, visited_on, recorded_by, note)
            values (:t, :f, :m, :s, :d, :r, :n) returning id, visited_at
        """),
        {"t": tenant_id, "f": facility_id, "m": member_id, "s": ent["subscription_id"], "d": today,
         "r": recorded_by, "n": (note or "").strip()[:200]},
    ).mappings().first()
    left = None if ent["remaining"] is None else ent["remaining"] - 1
    return {"id": str(row["id"]), "visited_at": row["visited_at"].isoformat(), "facility": fac["name"],
            "remaining": left, "rule": ent["rule"], "subscription_id": ent["subscription_id"]}


def plan_facility_map(db, tenant_id: str) -> dict[str, list[dict]]:
    """plan_id -> included facilities with their rule, for the package list."""
    rows = db.execute(
        text("""
            select pf.plan_id, f.id as facility_id, f.name, pf.allowance_count, pf.period, pf.window_days
            from plan_facilities pf join facilities f on f.id = pf.facility_id
            where pf.tenant_id = :t order by f.name
        """),
        {"t": tenant_id},
    ).mappings().all()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(str(r["plan_id"]), []).append({
            "facility_id": str(r["facility_id"]), "name": r["name"], "count": r["allowance_count"],
            "period": r["period"], "window_days": r["window_days"],
            "rule": describe_allowance(r["allowance_count"], r["period"], r["window_days"]),
        })
    return out
