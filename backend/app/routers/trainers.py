from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import GeoIn, parse_uuid, require_at_gym
from ..db import get_db
from ..security import require_roles

router = APIRouter(prefix="/trainers", tags=["trainers"])

TrainerUser = Depends(require_roles("trainer", "admin"))


class SessionIn(BaseModel):
    duration_minutes: int = Field(..., ge=1, le=300)
    notes: str = Field("", max_length=2000)
    weight_kg: float | None = Field(None, gt=0, lt=400)


def _assert_assigned(db, trainer_id: str, client_id: str, tenant_id: str) -> None:
    found = db.execute(
        text("""
            select 1 from pt_assignments
            where trainer_id = :tr and client_id = :cl and tenant_id = :t
        """),
        {"tr": trainer_id, "cl": client_id, "t": tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "This client is not assigned to you")


@router.post("/clock-in")
def clock_in(body: GeoIn, user: dict = TrainerUser, db=Depends(get_db)):
    # Clock-in needs the trainer to be inside the gym geofence. Clock-out does not, because they leave.
    require_at_gym(db, user["tenant_id"], body.latitude, body.longitude)

    open_shift = db.execute(
        text("select id from trainer_shifts where trainer_id = :u and clock_out is null"),
        {"u": user["id"]},
    ).first()
    if open_shift is not None:
        raise HTTPException(409, "You are already clocked in")

    row = db.execute(
        text("insert into trainer_shifts (tenant_id, trainer_id) values (:t, :u) returning id, clock_in"),
        {"t": user["tenant_id"], "u": user["id"]},
    ).mappings().first()
    db.commit()
    return {"shift_id": str(row["id"]), "clock_in": row["clock_in"].isoformat()}


@router.post("/clock-out")
def clock_out(user: dict = TrainerUser, db=Depends(get_db)):
    closed = db.execute(
        text("""
            update trainer_shifts set clock_out = now()
            where trainer_id = :u and clock_out is null
            returning id
        """),
        {"u": user["id"]},
    ).first()
    if closed is None:
        raise HTTPException(409, "You are not clocked in")
    db.commit()
    return {"ok": True}


@router.get("/shift")
def current_shift(user: dict = TrainerUser, db=Depends(get_db)):
    row = db.execute(
        text("""
            select id, clock_in from trainer_shifts
            where trainer_id = :u and clock_out is null
        """),
        {"u": user["id"]},
    ).mappings().first()
    if row is None:
        return {"shift": None}
    return {"shift": {"shift_id": str(row["id"]), "clock_in": row["clock_in"].isoformat()}}


@router.get("/clients")
def my_clients(user: dict = TrainerUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select u.id as client_id, u.full_name, u.email
            from pt_assignments p
            join users u on u.id = p.client_id
            where p.trainer_id = :u and p.tenant_id = :t
            order by u.full_name
        """),
        {"u": user["id"], "t": user["tenant_id"]},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/clients/{client_id}/sessions")
def log_session(client_id: str, body: SessionIn, user: dict = TrainerUser, db=Depends(get_db)):
    cid = parse_uuid(client_id)
    _assert_assigned(db, user["id"], cid, user["tenant_id"])
    db.execute(
        text("""
            insert into pt_logs (tenant_id, trainer_id, client_id, duration_minutes, weight_kg, notes)
            values (:t, :tr, :cl, :d, :w, :n)
        """),
        {
            "t": user["tenant_id"],
            "tr": user["id"],
            "cl": cid,
            "d": body.duration_minutes,
            "w": body.weight_kg,
            "n": body.notes,
        },
    )
    db.commit()
    return {"ok": True}


@router.get("/clients/{client_id}/sessions")
def client_sessions(client_id: str, user: dict = TrainerUser, db=Depends(get_db)):
    cid = parse_uuid(client_id)
    _assert_assigned(db, user["id"], cid, user["tenant_id"])
    rows = db.execute(
        text("""
            select session_date, duration_minutes, weight_kg, notes
            from pt_logs
            where trainer_id = :tr and client_id = :cl and tenant_id = :t
            order by session_date desc
            limit 50
        """),
        {"tr": user["id"], "cl": cid, "t": user["tenant_id"]},
    ).mappings().all()
    return [dict(r) for r in rows]
