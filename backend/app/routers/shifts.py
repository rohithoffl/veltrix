"""Trainer clock-in/out (geofenced) and the owner's shift report."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import GeoIn, audit, parse_uuid, require_at_gym, today_for
from ..db import get_db
from ..security import AdminUser, StaffUser, User

router = APIRouter(prefix="/shifts", tags=["shifts"])


class CloseIn(BaseModel):
    clock_out: datetime


@router.post("/clock-in")
def clock_in(body: GeoIn, user: User = StaffUser, db=Depends(get_db)):
    require_at_gym(db, user.tenant_id, body.latitude, body.longitude)
    try:
        with db.begin_nested():
            row = db.execute(
                text("insert into trainer_shifts (tenant_id, trainer_id) values (:t, :u) returning id, clock_in"),
                {"t": user.tenant_id, "u": user.id},
            ).mappings().first()
    except IntegrityError:
        raise HTTPException(409, "You are already clocked in")
    db.commit()
    return {"shift_id": str(row["id"]), "clock_in": row["clock_in"].isoformat()}


@router.post("/clock-out")
def clock_out(user: User = StaffUser, db=Depends(get_db)):
    closed = db.execute(
        text("update trainer_shifts set clock_out = now() where trainer_id = :u and clock_out is null returning id"),
        {"u": user.id},
    ).first()
    if closed is None:
        raise HTTPException(409, "You are not clocked in")
    db.commit()
    return {"ok": True}


@router.get("/me")
def my_shift(user: User = StaffUser, db=Depends(get_db)):
    row = db.execute(
        text("select id, clock_in from trainer_shifts where trainer_id = :u and clock_out is null"), {"u": user.id}
    ).mappings().first()
    today = today_for(user.timezone)
    week_minutes = db.execute(
        text("""
            select coalesce(sum(extract(epoch from coalesce(clock_out, now()) - clock_in)) / 60, 0)
            from trainer_shifts where trainer_id = :u and (clock_in at time zone :tz)::date > :d
        """),
        {"u": user.id, "tz": user.timezone, "d": today - timedelta(days=7)},
    ).scalar()
    return {
        "shift": {"shift_id": str(row["id"]), "clock_in": row["clock_in"].isoformat()} if row else None,
        "hours_7d": round(float(week_minutes) / 60, 1),
    }


@router.get("/report")
def shift_report(date_from: date | None = None, date_to: date | None = None, user: User = AdminUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    f = date_from or today - timedelta(days=13)
    t = date_to or today
    rows = db.execute(
        text("""
            select s.id, s.trainer_id, u.full_name, s.clock_in, s.clock_out,
                   round((extract(epoch from coalesce(s.clock_out, now()) - s.clock_in) / 3600)::numeric, 2) as hours,
                   (s.clock_out is null and s.clock_in < now() - interval '14 hours') as looks_forgotten
            from trainer_shifts s join users u on u.id = s.trainer_id
            where s.tenant_id = :t and (s.clock_in at time zone :tz)::date between :f and :to
            order by s.clock_in desc
        """),
        {"t": user.tenant_id, "tz": user.timezone, "f": f, "to": t},
    ).mappings().all()
    totals: dict[str, dict] = {}
    for r in rows:
        k = str(r["trainer_id"])
        totals.setdefault(k, {"trainer_id": k, "full_name": r["full_name"], "hours": 0.0, "shifts": 0})
        totals[k]["hours"] = round(totals[k]["hours"] + float(r["hours"]), 2)
        totals[k]["shifts"] += 1
    return {"from": f, "to": t, "totals": list(totals.values()), "shifts": [dict(r) for r in rows]}


@router.post("/{shift_id}/close")
def close_shift(shift_id: str, body: CloseIn, user: User = AdminUser, db=Depends(get_db)):
    """For a trainer who forgot to clock out."""
    sid = parse_uuid(shift_id)
    found = db.execute(
        text("""
            update trainer_shifts set clock_out = :c
            where id = :s and tenant_id = :t and clock_out is null and clock_in < :c and :c <= now()
            returning id
        """),
        {"c": body.clock_out, "s": sid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(400, "Shift not found, already closed, or the time is not valid")
    audit(db, user.tenant_id, user.id, "shift.closed_by_owner", sid, {"clock_out": body.clock_out})
    db.commit()
    return {"ok": True}
