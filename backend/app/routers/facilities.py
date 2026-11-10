"""Facilities included in packages (steam, sauna...): set-up, per-package allowance, front-desk visits, member view."""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import audit, parse_uuid, today_for
from ..db import get_db
from ..security import AdminUser, MemberUser, StaffUser, User
from ..services.facilities import describe_allowance, member_status, record_visit

router = APIRouter(prefix="/gym/facilities", tags=["facilities"])

UNDO_MINUTES = 15  # a trainer can undo their own mistake for this long; the owner can undo any time


class FacilityIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    active: bool = True


class PlanFacilityIn(BaseModel):
    facility_id: str
    count: int | None = Field(None, ge=1, le=1000)   # None = unlimited
    period: Literal["package", "month", "week", "day"] = "package"
    window_days: int | None = Field(None, ge=1, le=3660)

    @model_validator(mode="after")
    def _sane(self):
        if self.count is None and self.window_days is not None:
            raise ValueError("A time window needs a number of visits. Leave the window empty for unlimited.")
        return self


class PlanFacilitiesIn(BaseModel):
    items: list[PlanFacilityIn] = Field(default_factory=list, max_length=20)


class VisitIn(BaseModel):
    member_id: str
    facility_id: str
    note: str = Field("", max_length=200)


def _visit_rows(db, tenant_id: str, where: str, params: dict, limit: int) -> list[dict]:
    rows = db.execute(
        text(f"""
            select v.id, v.visited_at, v.visited_on, v.undone, v.note, f.name as facility, f.id as facility_id,
                   m.id as member_id, m.full_name as member, m.member_code, r.full_name as recorded_by
            from facility_visits v
            join facilities f on f.id = v.facility_id
            join users m on m.id = v.member_id
            left join users r on r.id = v.recorded_by
            where v.tenant_id = :t {where}
            order by v.visited_at desc limit :lim
        """),
        {"t": tenant_id, "lim": limit, **params},
    ).mappings().all()
    return [{
        "id": str(r["id"]), "visited_at": r["visited_at"].isoformat(), "visited_on": r["visited_on"].isoformat(),
        "undone": r["undone"], "note": r["note"], "facility": r["facility"], "facility_id": str(r["facility_id"]),
        "member_id": str(r["member_id"]), "member": r["member"], "member_code": r["member_code"],
        "recorded_by": r["recorded_by"] or "",
    } for r in rows]


@router.get("")
def list_facilities(user: User = StaffUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    rows = db.execute(
        text("""
            select f.id, f.name, f.active,
                   (select count(*) from facility_visits v where v.facility_id = f.id and v.visited_on = :d and not v.undone) as today,
                   (select count(*) from facility_visits v where v.facility_id = f.id) as total_visits,
                   (select count(*) from plan_facilities pf where pf.facility_id = f.id) as packages
            from facilities f where f.tenant_id = :t order by lower(f.name)
        """),
        {"t": user.tenant_id, "d": today},
    ).mappings().all()
    return [{**dict(r), "id": str(r["id"])} for r in rows]


@router.post("", status_code=201)
def create_facility(body: FacilityIn, user: User = AdminUser, db=Depends(get_db)):
    try:
        with db.begin_nested():
            row = db.execute(
                text("insert into facilities (tenant_id, name, active) values (:t, :n, :a) returning id"),
                {"t": user.tenant_id, "n": body.name.strip(), "a": body.active},
            ).mappings().first()
    except IntegrityError:
        raise HTTPException(409, "You already have a facility with that name")
    audit(db, user.tenant_id, user.id, "facility.create", str(row["id"]), {"name": body.name.strip()})
    db.commit()
    return {"id": str(row["id"])}


@router.put("/plans/{plan_id}")
def set_plan_facilities(plan_id: str, body: PlanFacilitiesIn, user: User = AdminUser, db=Depends(get_db)):
    """Replaces the facilities one package includes, with the allowance rule for each."""
    pid = parse_uuid(plan_id)
    plan = db.execute(
        text("select id, name from membership_plans where id = :p and tenant_id = :t"), {"p": pid, "t": user.tenant_id}
    ).mappings().first()
    if plan is None:
        raise HTTPException(404, "Package not found")
    seen: set[str] = set()
    for item in body.items:
        fid = parse_uuid(item.facility_id)
        if fid in seen:
            raise HTTPException(400, "A facility can be added to a package only once")
        seen.add(fid)
    known = {str(r[0]) for r in db.execute(
        text("select id from facilities where tenant_id = :t and id = any(cast(:ids as uuid[]))"),
        {"t": user.tenant_id, "ids": list(seen)},
    ).all()}
    if known != seen:
        raise HTTPException(404, "One of those facilities was not found")
    db.execute(text("delete from plan_facilities where plan_id = :p and tenant_id = :t"), {"p": pid, "t": user.tenant_id})
    for item in body.items:
        db.execute(
            text("""
                insert into plan_facilities (plan_id, facility_id, tenant_id, allowance_count, period, window_days)
                values (:p, :f, :t, :c, :pe, :w)
            """),
            {"p": pid, "f": parse_uuid(item.facility_id), "t": user.tenant_id, "c": item.count,
             "pe": item.period, "w": item.window_days},
        )
    audit(db, user.tenant_id, user.id, "facility.plan_set", str(pid),
          {"plan": plan["name"], "count": len(body.items)})
    db.commit()
    return {"ok": True, "items": [
        {"facility_id": i.facility_id, "rule": describe_allowance(i.count, i.period, i.window_days)} for i in body.items
    ]}


@router.put("/{facility_id}")
def update_facility(facility_id: str, body: FacilityIn, user: User = AdminUser, db=Depends(get_db)):
    fid = parse_uuid(facility_id)
    try:
        with db.begin_nested():
            n = db.execute(
                text("update facilities set name = :n, active = :a where id = :f and tenant_id = :t"),
                {"n": body.name.strip(), "a": body.active, "f": fid, "t": user.tenant_id},
            ).rowcount
    except IntegrityError:
        raise HTTPException(409, "You already have a facility with that name")
    if not n:
        raise HTTPException(404, "Facility not found")
    audit(db, user.tenant_id, user.id, "facility.update", fid, {"name": body.name.strip(), "active": body.active})
    db.commit()
    return {"ok": True}


@router.delete("/{facility_id}")
def delete_facility(facility_id: str, user: User = AdminUser, db=Depends(get_db)):
    fid = parse_uuid(facility_id)
    fac = db.execute(
        text("select name from facilities where id = :f and tenant_id = :t"), {"f": fid, "t": user.tenant_id}
    ).mappings().first()
    if fac is None:
        raise HTTPException(404, "Facility not found")
    used = db.execute(text("select 1 from facility_visits where facility_id = :f limit 1"), {"f": fid}).first()
    if used is not None:
        raise HTTPException(409, "Visits are recorded for this facility, so it cannot be deleted. Switch it off instead.")
    db.execute(text("delete from facilities where id = :f and tenant_id = :t"), {"f": fid, "t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "facility.delete", fid, {"name": fac["name"]})
    db.commit()
    return {"ok": True}


@router.get("/me")
def my_facilities(user: User = MemberUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    return {
        "items": member_status(db, user.tenant_id, user.id, today),
        "recent": _visit_rows(db, user.tenant_id, "and v.member_id = :m and not v.undone", {"m": user.id}, 10),
    }


@router.get("/members/{member_id}")
def member_facilities(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    m = db.execute(
        text("select id, full_name, member_code, active from users where id = :m and tenant_id = :t and role = 'member'"),
        {"m": mid, "t": user.tenant_id},
    ).mappings().first()
    if m is None:
        raise HTTPException(404, "Member not found")
    today = today_for(user.timezone)
    return {
        "member": {"id": str(m["id"]), "full_name": m["full_name"], "member_code": m["member_code"], "active": m["active"]},
        "items": member_status(db, user.tenant_id, mid, today),
        "recent": _visit_rows(db, user.tenant_id, "and v.member_id = :m and not v.undone", {"m": mid}, 20),
    }


@router.post("/visits", status_code=201)
def add_visit(body: VisitIn, user: User = StaffUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    out = record_visit(db, user.tenant_id, parse_uuid(body.member_id), parse_uuid(body.facility_id), today, user.id, body.note)
    audit(db, user.tenant_id, user.id, "facility.visit", out["id"], {"facility": out["facility"]})
    db.commit()
    return out


@router.get("/visits")
def visit_log(
    on: date | None = None,
    start: date | None = None,
    end: date | None = None,
    facility_id: str | None = None,
    member_id: str | None = None,
    limit: int = Query(200, ge=1, le=500),
    user: User = StaffUser,
    db=Depends(get_db),
):
    """Front-desk log. Defaults to today; pass `on` for one day or `start`/`end` for a range (max 92 days)."""
    today = today_for(user.timezone)
    if start or end:
        s, e = start or (end - timedelta(days=30)), end or today
        if e < s or (e - s).days > 92:
            raise HTTPException(400, "Pick a range of up to 92 days")
    else:
        s = e = on or today
    where, params = "and v.visited_on between :s and :e", {"s": s, "e": e}
    if facility_id:
        where += " and v.facility_id = :f"
        params["f"] = parse_uuid(facility_id)
    if member_id:
        where += " and v.member_id = :m"
        params["m"] = parse_uuid(member_id)
    items = _visit_rows(db, user.tenant_id, where, params, limit)
    return {"start": s.isoformat(), "end": e.isoformat(), "items": items,
            "count": sum(1 for i in items if not i["undone"])}


@router.post("/visits/{visit_id}/undo")
def undo_visit(visit_id: str, user: User = StaffUser, db=Depends(get_db)):
    """Marks a mistaken visit as undone (kept in the log, not counted). Trainers: own entries within 15 minutes."""
    vid = parse_uuid(visit_id)
    v = db.execute(
        text("""
            select id, recorded_by, undone, visited_at > now() - make_interval(mins => :m) as recent
            from facility_visits where id = :v and tenant_id = :t for update
        """),
        {"v": vid, "t": user.tenant_id, "m": UNDO_MINUTES},
    ).mappings().first()
    if v is None:
        raise HTTPException(404, "Visit not found")
    if v["undone"]:
        raise HTTPException(409, "This visit is already undone")
    if user.role != "admin" and (str(v["recorded_by"]) != str(user.id) or not v["recent"]):
        raise HTTPException(403, f"You can only undo your own entry, within {UNDO_MINUTES} minutes. Ask the owner.")
    db.execute(text("update facility_visits set undone = true where id = :v"), {"v": vid})
    audit(db, user.tenant_id, user.id, "facility.visit_undo", vid)
    db.commit()
    return {"ok": True}
