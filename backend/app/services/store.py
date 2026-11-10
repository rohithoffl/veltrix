"""Shop pricing and stock, shared by member requests and desk sales."""
from fastapi import HTTPException
from sqlalchemy import text

from ..tiers import shop_sections_for

OPEN_REQUEST_LIMIT = 5  # a member can have this many requests waiting at once


def price_items(db, tenant_id: str, wanted: dict[str, int], *, take_stock: bool) -> tuple[int, list[dict]]:
    """
    Prices, stock and which shop sections are on always come from the database, never from the browser.
    `wanted` maps item id to quantity. Returns (total in rupees, lines). With take_stock the stock goes down; rows are
    locked in a fixed order so two desks closing at the same moment can't deadlock, and a short item stops the whole sale.
    """
    sections = set(shop_sections_for(db, tenant_id))
    total, lines = 0, []
    for iid, qty in sorted(wanted.items()):
        item = db.execute(
            text("select id, name, price_inr, stock, section from inventory_items where id = :i and tenant_id = :t and active"
                 + (" for update" if take_stock else "")),
            {"i": iid, "t": tenant_id},
        ).mappings().first()
        if item is None or item["section"] not in sections:
            raise HTTPException(404, "An item is no longer on sale")
        if item["stock"] < qty:
            raise HTTPException(409, f"Only {item['stock']} left of {item['name']}")
        if take_stock:
            db.execute(text("update inventory_items set stock = stock - :q where id = :i"), {"q": qty, "i": iid})
        total += item["price_inr"] * qty
        lines.append({"item_id": str(item["id"]), "name": item["name"], "qty": qty, "unit_price_inr": item["price_inr"]})
    return total, lines


def take_stock_for_lines(db, tenant_id: str, lines: list[dict]) -> None:
    """Lower stock for the lines of a request being closed. The prices the member saw are kept as they were."""
    wanted: dict[str, int] = {}
    for line in lines:
        wanted[line["item_id"]] = wanted.get(line["item_id"], 0) + int(line["qty"])
    price_items(db, tenant_id, wanted, take_stock=True)
