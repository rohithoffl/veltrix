from fastapi import APIRouter, Depends
from sqlalchemy import text

from ..common import today_local
from ..config import settings
from ..db import get_db
from ..payments import start_checkout
from ..security import current_user

router = APIRouter(prefix="/memberships", tags=["memberships"])


@router.get("/me")
def my_membership(user: dict = Depends(current_user), db=Depends(get_db)):
    row = db.execute(
        text("""
            select t.membership_price_inr, m.valid_until
            from tenants t
            left join memberships m on m.user_id = :u
            where t.id = :t
        """),
        {"u": user["id"], "t": user["tenant_id"]},
    ).mappings().first()

    until = row["valid_until"]
    return {
        "active": until is not None and until >= today_local(),
        "valid_until": until.isoformat() if until else None,
        "price_inr": row["membership_price_inr"],
        "days": settings.membership_days,
    }


@router.post("/checkout")
def membership_checkout(user: dict = Depends(current_user), db=Depends(get_db)):
    price = db.execute(
        text("select membership_price_inr from tenants where id = :t"),
        {"t": user["tenant_id"]},
    ).scalar()
    return start_checkout(db, user["tenant_id"], user["id"], "membership", price, [])
