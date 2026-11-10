"""Badges, streak freezes and owner-set rewards: what members see, and how staff hand rewards out."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, parse_uuid, require_user, today_for
from ..db import get_db
from ..security import AdminUser, MemberUser, StaffUser, User
from ..services.gamification import achievements, award_badges, award_rewards

router = APIRouter(tags=["rewards"])


class RewardIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    kind: Literal["streak", "visits"]
    threshold: int = Field(..., ge=1, le=1000)
    gift: Literal["store_item", "custom"]
    gift_text: str = Field("", max_length=160)
    active: bool = True


class GiveIn(BaseModel):
    item_id: str | None = None


def _rest(db, tenant_id: str) -> int:
    return db.execute(text("select streak_rest_days from tenants where id = :t"), {"t": tenant_id}).scalar() or 0


def _for(db, user: User, member_id: str) -> dict:
    today = today_for(user.timezone)
    award_badges(db, user.tenant_id, member_id, user.timezone)
    award_rewards(db, user.tenant_id, member_id, today)
    db.commit()
    return achievements(db, user.tenant_id, member_id, user.timezone, today, _rest(db, user.tenant_id))


@router.get("/me/achievements")
def my_achievements(user: User = MemberUser, db=Depends(get_db)):
    return _for(db, user, user.id)


@router.get("/members/{member_id}/achievements")
def member_achievements(member_id: str, user: User = StaffUser, db=Depends(get_db)):
    mid = parse_uuid(member_id)
    require_user(db, user.tenant_id, mid, "member")
    return _for(db, user, mid)


@router.post("/member-rewards/{reward_id}/give")
def give_reward(reward_id: str, body: GiveIn, user: User = StaffUser, db=Depends(get_db)):
    """Hand an earned reward over at the desk. A store-item reward takes one item out of stock."""
    rid = parse_uuid(reward_id)
    mr = db.execute(text("""
        select mr.id, mr.user_id, mr.status, r.gift, r.name from member_rewards mr join rewards r on r.id = mr.reward_id
        where mr.id = :id and mr.tenant_id = :t for update of mr
    """), {"id": rid, "t": user.tenant_id}).mappings().first()
    if mr is None:
        raise HTTPException(404, "Reward not found")
    if mr["status"] == "given":
        raise HTTPException(409, "This reward was already handed over")
    item_id, item_name = None, ""
    if mr["gift"] == "store_item":
        if not body.item_id:
            raise HTTPException(422, "Pick the store item the member chose")
        item = db.execute(text("""
            update inventory_items set stock = stock - 1
            where id = :i and tenant_id = :t and active and stock > 0 returning id, name
        """), {"i": parse_uuid(body.item_id), "t": user.tenant_id}).mappings().first()
        if item is None:
            raise HTTPException(409, "That item is out of stock or no longer on sale")
        item_id, item_name = item["id"], item["name"]
    db.execute(text("""
        update member_rewards set status = 'given', given_at = now(), given_by = :by, item_id = :i, item_name = :n
        where id = :id
    """), {"by": user.id, "i": item_id, "n": item_name, "id": rid})
    audit(db, user.tenant_id, user.id, "reward.given", str(rid), {"member": str(mr["user_id"]), "item": item_name})
    db.commit()
    return {"ok": True, "item_name": item_name}


# ---------------------------------------------------------------- owner: reward rules

@router.get("/gym/rewards")
def list_rewards(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(text("""
        select r.*, (select count(*) from member_rewards mr where mr.reward_id = r.id) as earned,
               (select count(*) from member_rewards mr where mr.reward_id = r.id and mr.status = 'given') as given
        from rewards r where r.tenant_id = :t order by r.active desc, r.kind, r.threshold
    """), {"t": user.tenant_id}).mappings().all()
    return [dict(r) for r in rows]


@router.post("/gym/rewards", status_code=201)
def create_reward(body: RewardIn, user: User = AdminUser, db=Depends(get_db)):
    rid = db.execute(text("""
        insert into rewards (tenant_id, name, kind, threshold, gift, gift_text, active)
        values (:t, :name, :kind, :threshold, :gift, :gift_text, :active) returning id
    """), {**body.model_dump(), "t": user.tenant_id}).scalar()
    audit(db, user.tenant_id, user.id, "reward.created", str(rid), body.model_dump())
    db.commit()
    return {"id": str(rid)}


@router.put("/gym/rewards/{reward_id}")
def update_reward(reward_id: str, body: RewardIn, user: User = AdminUser, db=Depends(get_db)):
    found = db.execute(text("""
        update rewards set name = :name, kind = :kind, threshold = :threshold, gift = :gift, gift_text = :gift_text,
          active = :active where id = :id and tenant_id = :t returning id
    """), {**body.model_dump(), "id": parse_uuid(reward_id), "t": user.tenant_id}).first()
    if found is None:
        raise HTTPException(404, "Reward not found")
    audit(db, user.tenant_id, user.id, "reward.updated", reward_id, body.model_dump())
    db.commit()
    return {"ok": True}


@router.delete("/gym/rewards/{reward_id}")
def delete_reward(reward_id: str, user: User = AdminUser, db=Depends(get_db)):
    rid = parse_uuid(reward_id)
    row = db.execute(text("select name from rewards where id = :i and tenant_id = :t for update"), {"i": rid, "t": user.tenant_id}).first()
    if row is None:
        raise HTTPException(404, "Reward not found")
    waiting = db.execute(text("select count(*) from member_rewards where reward_id = :i and status = 'earned'"), {"i": rid}).scalar()
    if waiting:
        raise HTTPException(409, f"{waiting} member{'s have' if waiting > 1 else ' has'} earned this reward and not received it yet. Hand it over first, or switch it off instead.")
    db.execute(text("delete from rewards where id = :i and tenant_id = :t"), {"i": rid, "t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "reward.deleted", rid, {"name": row[0]})
    db.commit()
    return {"ok": True}
