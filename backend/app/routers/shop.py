"""Fridge store: members buy, owners manage stock."""
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, parse_uuid
from ..db import get_db
from ..security import AdminUser, AnyUser, User
from ..services import razorpay

router = APIRouter(prefix="/shop", tags=["shop"])


class CartLine(BaseModel):
    item_id: str = Field(..., max_length=64)
    qty: int = Field(..., ge=1, le=50)


class CartIn(BaseModel):
    items: list[CartLine] = Field(..., min_length=1, max_length=50)


class ItemIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field("Drinks", min_length=1, max_length=40)
    price_inr: int = Field(..., ge=0, le=100_000)
    stock: int = Field(..., ge=0, le=100_000)


class ItemPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    category: str | None = Field(None, min_length=1, max_length=40)
    price_inr: int | None = Field(None, ge=0, le=100_000)
    stock: int | None = Field(None, ge=0, le=100_000)
    active: bool | None = None


@router.get("/items")
def list_items(user: User = AnyUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select id, name, category, price_inr, stock from inventory_items
            where tenant_id = :t and active order by category, name
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/checkout")
def checkout(body: CartIn, user: User = AnyUser, db=Depends(get_db)):
    """Prices and stock always come from the database, never from the browser."""
    razorpay.require_enabled()
    wanted: dict[str, int] = {}
    for line in body.items:
        iid = parse_uuid(line.item_id)
        wanted[iid] = wanted.get(iid, 0) + line.qty
    total, lines = 0, []
    for iid, qty in wanted.items():
        item = db.execute(
            text("select id, name, price_inr, stock from inventory_items where id = :i and tenant_id = :t and active"),
            {"i": iid, "t": user.tenant_id},
        ).mappings().first()
        if item is None:
            raise HTTPException(404, "An item in your cart is no longer available")
        if item["stock"] < qty:
            raise HTTPException(409, f"Only {item['stock']} left of {item['name']}")
        total += item["price_inr"] * qty
        lines.append({"item_id": str(item["id"]), "name": item["name"], "qty": qty, "unit_price_inr": item["price_inr"]})
    if total <= 0:
        raise HTTPException(400, "Cart total is zero")
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, amount_paise, items, description)
            values (:t, :u, 'fridge', 'razorpay', :a, cast(:items as jsonb), 'Fridge store') returning id
        """),
        {"t": user.tenant_id, "u": user.id, "a": total * 100, "items": json.dumps(lines)},
    ).scalar()
    order = razorpay.create_order(total * 100, str(pay_id), {"tenant_id": user.tenant_id, "payment_id": str(pay_id)})
    db.execute(text("update payments set razorpay_order_id = :o where id = :p"), {"o": order["id"], "p": pay_id})
    db.commit()
    return {"key_id": razorpay.settings.razorpay_key_id, "order_id": order["id"], "amount": total * 100,
            "currency": "INR", "description": "Fridge store"}


# ---------------------------------------------------------------- owner: inventory

@router.get("/inventory")
def inventory(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select i.id, i.name, i.category, i.price_inr, i.stock, i.active,
              coalesce((select sum((l->>'qty')::int) from payments p, jsonb_array_elements(p.items) l
                        where p.tenant_id = i.tenant_id and p.purpose = 'fridge' and p.status = 'paid'
                          and l->>'item_id' = i.id::text and p.paid_at > now() - interval '30 days'), 0) as sold_30d
            from inventory_items i where i.tenant_id = :t order by i.category, i.name
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/inventory", status_code=201)
def add_item(body: ItemIn, user: User = AdminUser, db=Depends(get_db)):
    iid = db.execute(
        text("""
            insert into inventory_items (tenant_id, name, category, price_inr, stock)
            values (:t, :name, :category, :price_inr, :stock) returning id
        """),
        {**body.model_dump(), "t": user.tenant_id},
    ).scalar()
    audit(db, user.tenant_id, user.id, "inventory.added", str(iid), body.model_dump())
    db.commit()
    return {"id": str(iid)}


@router.patch("/inventory/{item_id}")
def update_item(item_id: str, body: ItemPatch, user: User = AdminUser, db=Depends(get_db)):
    iid = parse_uuid(item_id)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(400, "Nothing to update")
    sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys come from the model, not the request
    found = db.execute(
        text(f"update inventory_items set {sets} where id = :id and tenant_id = :t returning id"),
        {**changes, "id": iid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Item not found")
    audit(db, user.tenant_id, user.id, "inventory.updated", iid, changes)
    db.commit()
    return {"ok": True}
