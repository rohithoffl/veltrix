"""Store purchases paid at the desk: to a member or a walk-in, stock goes down, no invoice."""
from sqlalchemy import text

from .conftest import auth


def _item(client, gym, name="Whey Shake", price=120, stock=5):
    return client.post("/shop/inventory", headers=auth(gym.owner), json={"name": name, "price_inr": price, "stock": stock}).json()["id"]


def test_store_sale_to_member_and_walk_in(client, gym, db):
    shake, water = _item(client, gym), _item(client, gym, "Water", 20, 10)
    m = gym.join()
    r = client.post("/billing/store-sale", headers=auth(gym.owner), json={
        "member_id": m["id"], "method": "cash", "items": [{"item_id": shake, "qty": 2}, {"item_id": water, "qty": 1}]})
    assert r.status_code == 201, r.text
    assert r.json()["amount_paise"] == 26000
    walk = client.post("/billing/store-sale", headers=auth(gym.owner), json={
        "customer_name": "Ravi", "method": "upi", "items": [{"item_id": shake, "qty": 1}]}).json()
    assert "walk-in: Ravi" in walk["description"]
    assert db.execute(text("select stock from inventory_items where id = :i"), {"i": shake}).scalar() == 2
    pays = client.get("/billing/payments?purpose=fridge", headers=auth(gym.owner)).json()
    assert pays["total_paise"] == 38000 and {p["full_name"] for p in pays["items"]} == {"Priya", "Walk-in"}
    assert all(p["invoice_id"] is None for p in pays["items"])
    ov = client.get("/dashboard/overview", headers=auth(gym.owner)).json()
    assert ov["revenue"][-1]["store"] == 38000


def test_store_sale_checks_stock_and_role(client, gym, db):
    shake = _item(client, gym, stock=1)
    r = client.post("/billing/store-sale", headers=auth(gym.owner), json={"method": "cash", "items": [{"item_id": shake, "qty": 2}]})
    assert r.status_code == 409
    assert db.execute(text("select stock from inventory_items where id = :i"), {"i": shake}).scalar() == 1
    assert client.post("/billing/store-sale", headers=auth(gym.trainer), json={"method": "cash", "items": [{"item_id": shake, "qty": 1}]}).status_code == 403
