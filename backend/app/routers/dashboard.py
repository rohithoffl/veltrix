"""Gym dashboard for owners and trainers: KPIs, chart series, and a drill-down for every chart point.

Trainers see the same dashboard without money: no revenue figures and no payment amounts.
"""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from ..common import today_for
from ..db import get_db
from ..tiers import require_feature
from ..security import StaffUser, User

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


@router.get("/overview")
def overview(user: User = StaffUser, db=Depends(get_db)):
    t, tz = user.tenant_id, user.timezone
    today = today_for(tz)
    this_month = _month_start(today)
    last_month = _add_months(this_month, -1)
    first_month = _add_months(this_month, -11)
    p = {"t": t, "tz": tz, "today": today}

    kpi = db.execute(text("""
        with cur as (
          select user_id, max(ends_on) ends_on from subscriptions
          where tenant_id = :t and kind = 'membership' and status = 'active' group by user_id
        )
        select
          (select count(*) from cur join users u on u.id = cur.user_id
             where u.active and cur.ends_on >= :today) as active_members,
          (select count(*) from cur join users u on u.id = cur.user_id
             where u.active and cur.ends_on between :today and :today + 6) as expiring_7d,
          (select count(*) from cur join users u on u.id = cur.user_id
             where u.active and cur.ends_on between :today - 30 and :today - 1) as lapsed_30d,
          (select count(*) from users where tenant_id = :t and role = 'member' and active and joined_on >= :ms) as new_this_month,
          (select count(*) from attendance_sessions where tenant_id = :t and session_date = :today) as checkins_today,
          (select count(*) from attendance_sessions where tenant_id = :t and session_date = :today and left_at is null) as inside_now,
          (select count(*) from trainer_shifts where tenant_id = :t and clock_out is null) as trainers_on_shift,
          (select coalesce(sum(amount_paise), 0) from payments where tenant_id = :t and status = 'paid'
             and (paid_at at time zone :tz)::date >= :ms) as revenue_month_paise,
          (select coalesce(sum(amount_paise), 0) from payments where tenant_id = :t and status = 'paid'
             and (paid_at at time zone :tz)::date >= :lms and (paid_at at time zone :tz)::date < :lms + (:today - :ms) + 1) as revenue_last_month_same_period_paise,
          (select count(*) from checkins c where c.tenant_id = :t and c.replied_at is null and c.created_at > now() - interval '14 days') as checkins_unanswered,
          (select count(*) from messages m where m.tenant_id = :t and m.sender_kind = 'member' and m.read_by_coach_at is null) as unread_messages,
          (select count(*) from coaching_plans cp where cp.tenant_id = :t and cp.status = 'needs_review') as plans_to_review,
          (select count(*) from member_streaks ms join users u on u.id = ms.user_id
             where ms.tenant_id = :t and u.active and ms.current_streak > 0 and ms.keep_by >= :today) as streaks_alive,
          (select count(*) from member_streaks ms join users u on u.id = ms.user_id
             where ms.tenant_id = :t and u.active and ms.current_streak > 0 and ms.keep_by = :today
               and ms.last_qualified_on < :today) as streaks_due_today,
          (select count(*) from member_rewards mr join users u on u.id = mr.user_id
             where mr.tenant_id = :t and mr.status = 'earned' and u.active) as rewards_due
    """), {**p, "ms": this_month, "lms": last_month}).mappings().first()

    revenue = db.execute(text("""
        select to_char(date_trunc('month', paid_at at time zone :tz), 'YYYY-MM') as month,
               sum(amount_paise) filter (where purpose = 'membership') as membership,
               sum(amount_paise) filter (where purpose = 'pt') as pt,
               sum(amount_paise) filter (where purpose = 'activity') as activity,
               sum(amount_paise) filter (where purpose in ('fridge', 'other')) as store,
               sum(amount_paise) as total
        from payments
        where tenant_id = :t and status = 'paid' and (paid_at at time zone :tz)::date >= :fm
        group by 1 order by 1
    """), {**p, "fm": first_month}).mappings().all()
    rev_by_month = {r["month"]: r for r in revenue}
    revenue_series = []
    for i in range(12):
        m = _add_months(first_month, i)
        key = m.strftime("%Y-%m")
        r = rev_by_month.get(key)
        revenue_series.append({
            "key": key, "label": m.strftime("%b"),
            "membership": int(r["membership"] or 0) if r else 0,
            "pt": int(r["pt"] or 0) if r else 0,
            "activity": int(r["activity"] or 0) if r else 0,
            "store": int(r["store"] or 0) if r else 0,
            "total": int(r["total"] or 0) if r else 0,
        })

    checkin_rows = db.execute(text("""
        select session_date, count(*) as visits, count(*) filter (where qualified) as qualified
        from attendance_sessions where tenant_id = :t and session_date > :today - 30
        group by session_date
    """), p).mappings().all()
    by_day = {r["session_date"]: r for r in checkin_rows}
    checkin_series = []
    for i in range(29, -1, -1):
        d = today - timedelta(days=i)
        r = by_day.get(d)
        checkin_series.append({"key": d.isoformat(), "label": d.strftime("%d %b"),
                               "visits": r["visits"] if r else 0, "qualified": r["qualified"] if r else 0})

    growth_rows = db.execute(text("""
        select to_char(date_trunc('month', joined_on), 'YYYY-MM') as month, count(*) as joined
        from users where tenant_id = :t and role = 'member' and joined_on >= :fm group by 1
    """), {**p, "fm": first_month}).mappings().all()
    joined = {r["month"]: r["joined"] for r in growth_rows}
    growth_series = []
    for i in range(12):
        m = _add_months(first_month, i)
        end = min(_add_months(m, 1) - timedelta(days=1), today)
        active = db.execute(text("""
            select count(distinct user_id) from subscriptions
            where tenant_id = :t and kind = 'membership' and status = 'active' and :d between starts_on and ends_on
        """), {"t": t, "d": end}).scalar()
        key = m.strftime("%Y-%m")
        growth_series.append({"key": key, "label": m.strftime("%b"), "joined": joined.get(key, 0), "active": active})

    mix = db.execute(text("""
        select s.plan_name as key, count(distinct s.user_id) as members
        from subscriptions s where s.tenant_id = :t and s.status = 'active' and s.kind = 'membership'
          and :today between s.starts_on and s.ends_on
        group by s.plan_name order by members desc
    """), p).mappings().all()

    activity_mix = db.execute(text("""
        select s.activity as key, count(distinct s.user_id) as members
        from subscriptions s where s.tenant_id = :t and s.status = 'active' and s.kind = 'activity'
          and s.activity is not null and :today between s.starts_on and s.ends_on
        group by s.activity order by members desc, s.activity
    """), p).mappings().all()
    kpi_extra = db.execute(text("""
        select count(distinct user_id) filter (where kind = 'activity') as activity_members,
               count(distinct user_id) filter (where kind = 'pt') as pt_members
        from subscriptions where tenant_id = :t and status = 'active' and :today between starts_on and ends_on
    """), p).mappings().first()

    hours = db.execute(text("""
        select extract(hour from entered_at at time zone :tz)::int as hour, count(*) as visits
        from attendance_sessions where tenant_id = :t and session_date > :today - 30
        group by 1 order by 1
    """), p).mappings().all()
    by_hour = {r["hour"]: r["visits"] for r in hours}
    hour_series = [{"key": str(h), "label": f"{h % 12 or 12}{'a' if h < 12 else 'p'}", "visits": by_hour.get(h, 0)}
                   for h in range(5, 23)]

    methods = db.execute(text("""
        select method as key, sum(amount_paise) as total, count(*) as count from payments
        where tenant_id = :t and status = 'paid' and (paid_at at time zone :tz)::date >= :ms
        group by method order by total desc
    """), {**p, "ms": this_month}).mappings().all()

    owner = user.role == "admin"
    kpi = {**dict(kpi), **dict(kpi_extra)}
    if not owner:
        kpi["revenue_month_paise"] = kpi["revenue_last_month_same_period_paise"] = None
    return {
        "today": today.isoformat(),
        "money": owner,
        "kpi": kpi,
        "revenue": revenue_series if owner else [],
        "checkins": checkin_series,
        "growth": growth_series,
        "plan_mix": [dict(r) for r in mix],
        "activity_mix": [dict(r) for r in activity_mix],
        "peak_hours": hour_series,
        "payment_methods": [{"key": r["key"], "count": r["count"], **({"total": int(r["total"])} if owner else {})}
                            for r in methods],
    }


Drill = Literal["revenue", "checkins", "joined", "active", "plan", "hour", "method", "expiring", "lapsed", "inside", "streak_due", "rewards_due"]


@router.get("/drill/{kind}", dependencies=[Depends(require_feature("analytics"))])
def drill(kind: Drill, key: str = Query("", max_length=80), user: User = StaffUser, db=Depends(get_db)):
    """Rows behind a chart point or KPI tile."""
    t, tz = user.tenant_id, user.timezone
    today = today_for(tz)
    p = {"t": t, "tz": tz, "today": today}

    def month_range(k: str) -> tuple[date, date]:
        try:
            start = date.fromisoformat(k + "-01")
        except ValueError:
            raise HTTPException(400, "Invalid month")
        return start, _add_months(start, 1)

    owner = user.role == "admin"
    if kind == "revenue" and not owner:
        raise HTTPException(403, "Only the owner can see revenue")

    if kind == "streak_due":
        rows = db.execute(text("""
            select u.id, u.full_name, u.member_code, ms.current_streak, ms.last_qualified_on
            from member_streaks ms join users u on u.id = ms.user_id
            where ms.tenant_id = :t and u.active and ms.current_streak > 0 and ms.keep_by = :today
              and ms.last_qualified_on < :today
            order by ms.current_streak desc
        """), p).mappings().all()
        return {"columns": ["full_name", "current_streak", "last_qualified_on"], "rows": [dict(r) for r in rows]}

    if kind == "rewards_due":
        rows = db.execute(text("""
            select u.id, u.full_name, u.member_code, r.name as reward_name, r.gift_text, mr.earned_on
            from member_rewards mr join users u on u.id = mr.user_id join rewards r on r.id = mr.reward_id
            where mr.tenant_id = :t and mr.status = 'earned' and u.active order by mr.earned_on
        """), p).mappings().all()
        return {"columns": ["full_name", "reward_name", "gift_text", "earned_on"], "rows": [dict(r) for r in rows]}

    if kind in ("revenue", "method"):
        if kind == "revenue":
            start, end = month_range(key)
            extra, params = "", {}
        else:
            start, end = today.replace(day=1), today + timedelta(days=1)
            extra, params = "and p.method = :m", {"m": key}
        rows = db.execute(text(f"""
            select p.paid_at, coalesce(u.full_name, 'Walk-in') as full_name, u.member_code, p.purpose, p.method,
                   p.description, p.amount_paise, i.number as invoice_number, i.id as invoice_id
            from payments p left join users u on u.id = p.user_id left join invoices i on i.payment_id = p.id
            where p.tenant_id = :t and p.status = 'paid'
              and (p.paid_at at time zone :tz)::date >= :s and (p.paid_at at time zone :tz)::date < :e {extra}
            order by p.paid_at desc
        """), {**p, "s": start, "e": end, **params}).mappings().all()
        if not owner:
            return {"columns": ["paid_at", "full_name", "description", "method"],
                    "rows": [{k: r[k] for k in ("paid_at", "full_name", "member_code", "description", "method")} for r in rows]}
        return {"columns": ["paid_at", "full_name", "description", "method", "amount_paise", "invoice_number"],
                "rows": [dict(r) for r in rows]}

    if kind in ("checkins", "inside"):
        d = today if kind == "inside" else _parse_date(key)
        only_inside = "and s.left_at is null" if kind == "inside" else ""
        rows = db.execute(text(f"""
            select u.full_name, u.member_code, s.entered_at, s.left_at, round(s.app_seconds / 60.0) as app_minutes,
                   s.qualified
            from attendance_sessions s join users u on u.id = s.user_id
            where s.tenant_id = :t and s.session_date = :d {only_inside} order by s.entered_at
        """), {**p, "d": d}).mappings().all()
        return {"columns": ["full_name", "entered_at", "left_at", "app_minutes", "qualified"], "rows": [dict(r) for r in rows]}

    if kind == "hour":
        try:
            hour = int(key)
        except ValueError:
            raise HTTPException(400, "Invalid hour")
        rows = db.execute(text("""
            select s.session_date, u.full_name, u.member_code, s.entered_at
            from attendance_sessions s join users u on u.id = s.user_id
            where s.tenant_id = :t and s.session_date > :today - 30
              and extract(hour from s.entered_at at time zone :tz) = :h
            order by s.entered_at desc limit 300
        """), {**p, "h": hour}).mappings().all()
        return {"columns": ["session_date", "full_name", "entered_at"], "rows": [dict(r) for r in rows]}

    if kind == "joined":
        start, end = month_range(key)
        rows = db.execute(text("""
            select u.full_name, u.member_code, u.joined_on, u.phone_last4 from users u
            where u.tenant_id = :t and u.role = 'member' and u.joined_on >= :s and u.joined_on < :e order by u.joined_on
        """), {**p, "s": start, "e": end}).mappings().all()
        return {"columns": ["joined_on", "full_name", "member_code"], "rows": [dict(r) for r in rows]}

    if kind in ("active", "plan", "expiring", "lapsed"):
        if kind == "active":
            start, end = month_range(key)
            d = min(end - timedelta(days=1), today)
            cond, params = ":d between s.starts_on and s.ends_on", {"d": d}
        elif kind == "plan":
            cond, params = "s.plan_name = :pn and :today between s.starts_on and s.ends_on", {"pn": key}
        elif kind == "expiring":
            cond, params = "s.ends_on between :today and :today + 6", {}
        else:
            cond, params = "s.ends_on between :today - 30 and :today - 1 and not exists (select 1 from subscriptions s2 where s2.user_id = s.user_id and s2.kind = 'membership' and s2.status = 'active' and s2.ends_on >= :today)", {}
        rows = db.execute(text(f"""
            select distinct on (u.id) u.id, u.full_name, u.member_code, s.plan_name, s.starts_on, s.ends_on
            from subscriptions s join users u on u.id = s.user_id
            where s.tenant_id = :t and s.kind = 'membership' and s.status = 'active' and u.active and {cond}
            order by u.id, s.ends_on desc
        """), {**p, **params}).mappings().all()
        rows = sorted((dict(r) for r in rows), key=lambda r: r["ends_on"])
        return {"columns": ["full_name", "member_code", "plan_name", "starts_on", "ends_on"], "rows": rows}

    raise HTTPException(404, "Unknown drill-down")


def _parse_date(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise HTTPException(400, "Invalid date")
