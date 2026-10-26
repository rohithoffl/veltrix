from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import parse_uuid
from ..db import get_db
from ..payments import start_checkout
from ..security import current_user

router = APIRouter(prefix="/shop", tags=["shop"])


class CartLine(BaseModel):
    item_id: str = Field(..., max_length=64)
    qty: int = Field(..., ge=1, le=50)


class CartIn(BaseModel):
    items: list[CartLine] = Field(..., min_length=1, max_length=50)


@router.get("/items")
def list_items(user: dict = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(
        text("""
            select id, name, price_inr, stock
            from inventory_items
            where tenant_id = :t and active
            order by name
        """),
        {"t": user["tenant_id"]},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/checkout")
def checkout(body: CartIn, user: dict = Depends(current_user), db=Depends(get_db)):
    # Merge duplicate lines and check every item against the database. Prices and stock never come from the browser.
    wanted: dict[str, int] = {}
    for line in body.items:
        item_id = parse_uuid(line.item_id)
        wanted[item_id] = wanted.get(item_id, 0) + line.qty

    total = 0
    lines: list[dict] = []
    for item_id, qty in wanted.items():
        item = db.execute(
            text("""
                select id, name, price_inr, stock
                from inventory_items
                where id = :i and tenant_id = :t and active
            """),
            {"i": item_id, "t": user["tenant_id"]},
        ).mappings().first()

        if item is None:
            raise HTTPException(404, "An item in your cart is no longer available")
        if item["stock"] < qty:
            raise HTTPException(409, f"Only {item['stock']} left of {item['name']}")

        total += item["price_inr"] * qty
        lines.append({
            "item_id": str(item["id"]),
            "name": item["name"],
            "qty": qty,
            "unit_price_inr": item["price_inr"],
        })

    if total <= 0:
        raise HTTPException(400, "Cart total is zero")

    return start_checkout(db, user["tenant_id"], user["id"], "fridge_order", total, lines)
