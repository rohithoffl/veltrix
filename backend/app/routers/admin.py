from datetime import date as Date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..common import GeoIn, grant_membership, parse_uuid, require_user_role, today_local
from ..db import get_db
from ..security import hash_password, require_roles

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Depends(require_roles("admin"))


class UserIn(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(..., min_length=8)
    role: Literal["member", "trainer", "admin"] = "member"

    @field_validator("password")
    @classmethod
    def _bcrypt_limit(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Password must be 72 bytes or fewer")
        return value


class GrantIn(BaseModel):
    days: int = Field(30, ge=1, le=365)


class InventoryIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    price_inr: int = Field(..., ge=0)
    stock: int = Field(..., ge=0)


class InventoryPatch(BaseModel):
    price_inr: int | None = Field(None, ge=0)
    stock: int | None = Field(None, ge=0)
    active: bool | None = None


class GymIn(GeoIn):
    name: str = Field(..., min_length=1, max_length=100)
    radius_m: int = Field(50, ge=20, le=1000)


class AssignmentIn(BaseModel):
    trainer_id: str
    client_id: str


# ---------- Members and staff ----------

@router.get("/users")
def list_users(admin: dict = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select u.id, u.full_name, u.email, u.role, m.valid_until
            from users u
            left join memberships m on m.user_id = u.id
            where u.tenant_id = :t
            order by u.full_name
        """),
        {"t": admin["tenant_id"]},
    ).mappings().all()
    return [{**dict(r), "valid_until": r["valid_until"].isoformat() if r["valid_until"] else None} for r in rows]


@router.post("/users", status_code=201)
def create_user(body: UserIn, admin: dict = AdminUser, db=Depends(get_db)):
    try:
        row = db.execute(
            text("""
                insert into users (tenant_id, full_name, email, password_hash, role)
                values (:t, :f, :e, :h, :r)
                returning id
            """),
            {
                "t": admin["tenant_id"],
                "f": body.full_name.strip(),
                "e": body.email.strip().lower(),
                "h": hash_password(body.password),
                "r": body.role,
            },
        ).mappings().first()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email is already registered in this gym")
    return {"id": str(row["id"])}


@router.post("/memberships/{user_id}/grant")
def grant(user_id: str, body: GrantIn, admin: dict = AdminUser, db=Depends(get_db)):
    uid = parse_uuid(user_id)
    require_user_role(db, admin["tenant_id"], uid, "member")
    until = grant_membership(db, admin["tenant_id"], uid, body.days)
    db.commit()
    return {"valid_until": until.isoformat()}


# ---------- Attendance ----------

@router.get("/attendance")
def attendance_for_day(
    day: Date | None = Query(None, alias="date"),
    admin: dict = AdminUser,
    db=Depends(get_db),
):
    target = day or today_local()
    rows = db.execute(
        text("""
            select s.user_id, u.full_name, u.email, s.entered_at, s.left_at,
                   round(s.app_seconds / 60.0, 1) as app_minutes,
                   s.qualified, coalesce(ms.current_streak, 0) as current_streak
            from attendance_sessions s
            join users u on u.id = s.user_id
            left join member_streaks ms on ms.user_id = s.user_id
            where s.tenant_id = :t and s.session_date = :d
            order by s.entered_at desc
        """),
        {"t": admin["tenant_id"], "d": target},
    ).mappings().all()
    return [dict(r) for r in rows]


# ---------- Fridge inventory ----------

@router.get("/inventory")
def list_inventory(admin: dict = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select id, name, price_inr, stock, active
            from inventory_items where tenant_id = :t order by name
        """),
        {"t": admin["tenant_id"]},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/inventory", status_code=201)
def add_item(body: InventoryIn, admin: dict = AdminUser, db=Depends(get_db)):
    row = db.execute(
        text("""
            insert into inventory_items (tenant_id, name, price_inr, stock)
            values (:t, :n, :p, :s) returning id
        """),
        {"t": admin["tenant_id"], "n": body.name.strip(), "p": body.price_inr, "s": body.stock},
    ).mappings().first()
    db.commit()
    return {"id": str(row["id"])}


@router.patch("/inventory/{item_id}")
def update_item(item_id: str, body: InventoryPatch, admin: dict = AdminUser, db=Depends(get_db)):
    iid = parse_uuid(item_id)
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    if not changes:
        raise HTTPException(400, "Nothing to update")
    # Column names come from the InventoryPatch model fields, never from user input.
    assignments = ", ".join(f"{column} = :{column}" for column in changes)
    updated = db.execute(
        text(f"update inventory_items set {assignments} where id = :id and tenant_id = :t returning id"),
        {**changes, "id": iid, "t": admin["tenant_id"]},
    ).first()
    if updated is None:
        raise HTTPException(404, "Item not found")
    db.commit()
    return {"ok": True}


# ---------- Gym location (geofence) ----------

@router.get("/gym-location")
def get_gym(admin: dict = AdminUser, db=Depends(get_db)):
    row = db.execute(
        text("select name, latitude, longitude, radius_m from gym_locations where tenant_id = :t"),
        {"t": admin["tenant_id"]},
    ).mappings().first()
    if row is None:
        return {"configured": False}
    return {"configured": True, **dict(row)}


@router.put("/gym-location")
def set_gym(body: GymIn, admin: dict = AdminUser, db=Depends(get_db)):
    db.execute(
        text("""
            insert into gym_locations (tenant_id, name, latitude, longitude, radius_m)
            values (:t, :n, :la, :lo, :r)
            on conflict (tenant_id) do update set
              name = excluded.name, latitude = excluded.latitude,
              longitude = excluded.longitude, radius_m = excluded.radius_m
        """),
        {
            "t": admin["tenant_id"],
            "n": body.name.strip(),
            "la": body.latitude,
            "lo": body.longitude,
            "r": body.radius_m,
        },
    )
    db.commit()
    return {"ok": True}


# ---------- Personal training assignments ----------

@router.get("/pt-assignments")
def list_assignments(admin: dict = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select p.id, p.trainer_id, tr.full_name as trainer_name,
                   p.client_id, cl.full_name as client_name
            from pt_assignments p
            join users tr on tr.id = p.trainer_id
            join users cl on cl.id = p.client_id
            where p.tenant_id = :t
            order by tr.full_name, cl.full_name
        """),
        {"t": admin["tenant_id"]},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/pt-assignments", status_code=201)
def assign_client(body: AssignmentIn, admin: dict = AdminUser, db=Depends(get_db)):
    trainer_id = parse_uuid(body.trainer_id)
    client_id = parse_uuid(body.client_id)
    require_user_role(db, admin["tenant_id"], trainer_id, "trainer")
    require_user_role(db, admin["tenant_id"], client_id, "member")
    db.execute(
        text("""
            insert into pt_assignments (tenant_id, trainer_id, client_id)
            values (:t, :tr, :cl)
            on conflict (trainer_id, client_id) do nothing
        """),
        {"t": admin["tenant_id"], "tr": trainer_id, "cl": client_id},
    )
    db.commit()
    return {"ok": True}


@router.delete("/pt-assignments/{assignment_id}")
def remove_assignment(assignment_id: str, admin: dict = AdminUser, db=Depends(get_db)):
    aid = parse_uuid(assignment_id)
    db.execute(
        text("delete from pt_assignments where id = :id and tenant_id = :t"),
        {"id": aid, "t": admin["tenant_id"]},
    )
    db.commit()
    return {"ok": True}
