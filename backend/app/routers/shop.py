"""Shop (fridge, supplements, cafe, marketplace): members send requests, staff hand over and take payment, owners manage stock."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, parse_uuid
from ..db import get_db
from ..security import AdminUser, AnyUser, MemberUser, StaffUser, User
from ..services.store import OPEN_REQUEST_LIMIT, price_items, take_stock_for_lines
from ..tiers import SHOP_SECTION_LABELS, require_any_shop, shop_sections_for

# Each shelf is a module the Veltrix team switches on per gym; with all of them off the whole shop answers 403.
router = APIRouter(prefix="/shop", tags=["shop"], dependencies=[Depends(require_any_shop())])


class CartLine(BaseModel):
    item_id: str = Field(..., max_length=64)
    qty: int = Field(..., ge=1, le=50)


class OrderIn(BaseModel):
    items: list[CartLine] = Field(..., min_length=1, max_length=50)
    note: str = Field("", max_length=200)


class CloseIn(BaseModel):
    method: str = Field(..., pattern="^(cash|upi|card)$")
    reference: str = Field("", max_length=80)


class ItemIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field("Drinks", min_length=1, max_length=40)
    price_inr: int = Field(..., ge=0, le=100_000)
    stock: int = Field(..., ge=0, le=100_000)
    section: str = Field("store", pattern="^(store|supplements|cafe|marketplace)$")


class ItemPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    category: str | None = Field(None, min_length=1, max_length=40)
    price_inr: int | None = Field(None, ge=0, le=100_000)
    stock: int | None = Field(None, ge=0, le=100_000)
    active: bool | None = None
    section: str | None = Field(None, pattern="^(store|supplements|cafe|marketplace)$")


@router.get("/items")
def list_items(user: User = AnyUser, db=Depends(get_db)):
    sections = shop_sections_for(db, user.tenant_id)
    rows = db.execute(
        text("""
            select id, name, category, section, price_inr, stock from inventory_items
            where tenant_id = :t and active and section = any(:s) order by section, category, name
        """),
        {"t": user.tenant_id, "s": sections},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.get("/sections")
def list_sections(user: User = AnyUser, db=Depends(get_db)):
    """Which shelves this gym has switched on, with the names to show."""
    return [{"key": k, "label": SHOP_SECTION_LABELS[k]} for k in shop_sections_for(db, user.tenant_id)]


# ---------------------------------------------------------------- member requests
# A member asks for items; nothing is charged online. Staff hand the items over, take the payment at the desk and
# close the request, which is when stock goes down and the sale is recorded.

ORDER_COLUMNS = "id, lines, total_paise, note, status, created_at, closed_at, cancelled_by"


def _lines_out(rows):
    out = []
    for r in rows:
        d = dict(r)
        d["id"] = str(d["id"])
        out.append(d)
    return out


@router.post("/orders", status_code=201)
def request_items(body: OrderIn, user: User = MemberUser, db=Depends(get_db)):
    wanted: dict[str, int] = {}
    for line in body.items:
        iid = parse_uuid(line.item_id)
        wanted[iid] = wanted.get(iid, 0) + line.qty
    # One request at a time per member for the limit check, so two taps can't slip past it.
    db.execute(text("select id from users where id = :u for update"), {"u": user.id})
    open_now = db.execute(
        text("select count(*) from store_orders where member_id = :u and status = 'requested'"), {"u": user.id}
    ).scalar()
    if open_now >= OPEN_REQUEST_LIMIT:
        raise HTTPException(429, "You already have several requests waiting. Please wait for the desk to close them.")
    total, lines = price_items(db, user.tenant_id, wanted, take_stock=False)
    if total <= 0:
        raise HTTPException(400, "Nothing to request")
    oid = db.execute(
        text("""
            insert into store_orders (tenant_id, member_id, lines, total_paise, note)
            values (:t, :u, cast(:l as jsonb), :a, :n) returning id
        """),
        {"t": user.tenant_id, "u": user.id, "l": json.dumps(lines), "a": total * 100, "n": body.note.strip()},
    ).scalar()
    db.commit()
    return {"id": str(oid), "total_paise": total * 100, "lines": lines}


@router.get("/orders/mine")
def my_requests(user: User = MemberUser, db=Depends(get_db)):
    rows = db.execute(
        text(f"select {ORDER_COLUMNS} from store_orders where member_id = :u order by created_at desc limit 30"),
        {"u": user.id},
    ).mappings().all()
    return _lines_out(rows)


@router.post("/orders/{order_id}/cancel")
def cancel_my_request(order_id: str, user: User = MemberUser, db=Depends(get_db)):
    oid = parse_uuid(order_id)
    done = db.execute(
        text("""
            update store_orders set status = 'cancelled', cancelled_by = 'member', closed_at = now()
            where id = :i and member_id = :u and status = 'requested' returning id
        """),
        {"i": oid, "u": user.id},
    ).first()
    if done is None:
        raise HTTPException(409, "This request can no longer be cancelled")
    db.commit()
    return {"ok": True}


@router.get("/orders/open-count")
def open_count(user: User = StaffUser, db=Depends(get_db)):
    n = db.execute(
        text("select count(*) from store_orders where tenant_id = :t and status = 'requested'"), {"t": user.tenant_id}
    ).scalar()
    return {"open": int(n)}


@router.get("/orders")
def list_requests(
    status: str = Query("requested", pattern="^(requested|closed|cancelled|all)$"),
    user: User = StaffUser,
    db=Depends(get_db),
):
    rows = db.execute(
        text("""
            select o.id, o.lines, o.total_paise, o.note, o.status, o.created_at, o.closed_at, o.cancelled_by,
                   u.full_name as member_name, u.member_code
            from store_orders o join users u on u.id = o.member_id
            where o.tenant_id = :t and (:s = 'all' or o.status = :s)
            order by case when o.status = 'requested' then 0 else 1 end,
                     case when o.status = 'requested' then o.created_at end asc,
                     o.created_at desc
            limit 100
        """),
        {"t": user.tenant_id, "s": status},
    ).mappings().all()
    return _lines_out(rows)


def _lock_open(db, tenant_id: str, order_id: str) -> dict:
    row = db.execute(
        text("select id, member_id, lines, total_paise, status from store_orders where id = :i and tenant_id = :t for update"),
        {"i": order_id, "t": tenant_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "Request not found")
    if row["status"] != "requested":
        raise HTTPException(409, "This request is already closed")
    return dict(row)


@router.post("/orders/{order_id}/close")
def close_request(order_id: str, body: CloseIn, user: User = StaffUser, db=Depends(get_db)):
    """The items have been handed over and the payment taken. Records the sale and takes the stock."""
    order = _lock_open(db, user.tenant_id, parse_uuid(order_id))
    lines = order["lines"]
    take_stock_for_lines(db, user.tenant_id, lines)
    desc = "Store request: " + ", ".join(f"{x['qty']} x {x['name']}" for x in lines)
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, items, description,
                                  reference, recorded_by, paid_at)
            values (:t, :u, 'fridge', :m, 'paid', :a, cast(:items as jsonb), :d, :r, :by, now()) returning id
        """),
        {"t": user.tenant_id, "u": order["member_id"], "m": body.method, "a": order["total_paise"],
         "items": json.dumps(lines), "d": desc[:300], "r": body.reference.strip(), "by": user.id},
    ).scalar()
    db.execute(
        text("update store_orders set status = 'closed', closed_at = now(), closed_by = :by, payment_id = :p where id = :i"),
        {"by": user.id, "p": pay_id, "i": order["id"]},
    )
    audit(db, user.tenant_id, user.id, "store.request_closed", str(order["id"]),
          {"amount_paise": order["total_paise"], "method": body.method})
    db.commit()
    return {"payment_id": str(pay_id), "amount_paise": order["total_paise"]}


@router.post("/orders/{order_id}/decline")
def decline_request(order_id: str, user: User = StaffUser, db=Depends(get_db)):
    order = _lock_open(db, user.tenant_id, parse_uuid(order_id))
    db.execute(
        text("update store_orders set status = 'cancelled', cancelled_by = 'staff', closed_at = now(), closed_by = :by where id = :i"),
        {"by": user.id, "i": order["id"]},
    )
    audit(db, user.tenant_id, user.id, "store.request_declined", str(order["id"]))
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- owner: inventory

@router.get("/inventory")
def inventory(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select i.id, i.name, i.category, i.section, i.price_inr, i.stock, i.active,
              coalesce((select sum((l->>'qty')::int) from payments p, jsonb_array_elements(p.items) l
                        where p.tenant_id = i.tenant_id and p.purpose = 'fridge' and p.status = 'paid'
                          and l->>'item_id' = i.id::text and p.paid_at > now() - interval '30 days'), 0) as sold_30d
            from inventory_items i where i.tenant_id = :t order by i.section, i.category, i.name
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/inventory", status_code=201)
def add_item(body: ItemIn, user: User = AdminUser, db=Depends(get_db)):
    if body.section not in shop_sections_for(db, user.tenant_id):
        raise HTTPException(403, "This shelf is not switched on for your gym. Ask Veltrix support to add it.")
    iid = db.execute(
        text("""
            insert into inventory_items (tenant_id, name, category, section, price_inr, stock)
            values (:t, :name, :category, :section, :price_inr, :stock) returning id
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
    if "section" in changes and changes["section"] not in shop_sections_for(db, user.tenant_id):
        raise HTTPException(403, "This shelf is not switched on for your gym. Ask Veltrix support to add it.")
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


@router.delete("/inventory/{item_id}")
def delete_item(item_id: str, user: User = AdminUser, db=Depends(get_db)):
    """Past sales keep the item's name and price in their own record, so removing an item changes no history."""
    iid = parse_uuid(item_id)
    gone = db.execute(text("delete from inventory_items where id = :i and tenant_id = :t returning name"), {"i": iid, "t": user.tenant_id}).first()
    if gone is None:
        raise HTTPException(404, "Item not found")
    audit(db, user.tenant_id, user.id, "inventory.deleted", iid, {"name": gone[0]})
    db.commit()
    return {"ok": True}
