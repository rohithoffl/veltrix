"""Store requests (no online payment), the UPI scanner and per-gym shop shelves."""
import base64
import io
import uuid

from PIL import Image
from sqlalchemy import text

from .conftest import auth


def _item(client, gym, name="Whey Shake", price=120, stock=5, section="store"):
    r = client.post("/shop/inventory", headers=auth(gym.owner), json={"name": name, "price_inr": price, "stock": stock, "section": section})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _stock(db, iid):
    return db.execute(text("select stock from inventory_items where id = :i"), {"i": iid}).scalar()


def _ask(client, m, iid, qty=2, **extra):
    return client.post("/shop/orders", headers=auth(m["token"]), json={"items": [{"item_id": iid, "qty": qty}], **extra})


def test_request_close_flow_takes_stock_and_records_payment(client, gym, db):
    shake = _item(client, gym)
    m = gym.join()
    r = _ask(client, m, shake, 2, note="after my workout")
    assert r.status_code == 201, r.text
    assert r.json()["total_paise"] == 24000
    assert _stock(db, shake) == 5  # asking does not take stock
    assert client.get("/shop/orders/open-count", headers=auth(gym.trainer)).json() == {"open": 1}
    rows = client.get("/shop/orders", headers=auth(gym.trainer)).json()
    assert len(rows) == 1 and rows[0]["member_name"] == "Priya" and rows[0]["note"] == "after my workout"
    oid = rows[0]["id"]
    c = client.post(f"/shop/orders/{oid}/close", headers=auth(gym.trainer), json={"method": "upi", "reference": "UTR123"})
    assert c.status_code == 200, c.text
    assert c.json()["amount_paise"] == 24000
    assert _stock(db, shake) == 3
    pays = client.get("/billing/payments?purpose=fridge", headers=auth(gym.owner)).json()
    assert pays["total_paise"] == 24000 and pays["items"][0]["method"] == "upi"
    # A closed request cannot be closed twice (no double stock take, no double payment).
    again = client.post(f"/shop/orders/{oid}/close", headers=auth(gym.owner), json={"method": "cash"})
    assert again.status_code == 409
    assert _stock(db, shake) == 3
    assert client.get("/shop/orders/open-count", headers=auth(gym.owner)).json() == {"open": 0}
    mine = client.get("/shop/orders/mine", headers=auth(m["token"])).json()
    assert mine[0]["status"] == "closed"


def test_close_stops_when_stock_is_short(client, gym, db):
    shake = _item(client, gym, stock=3)
    m1, m2 = gym.join("Asha"), gym.join("Ben")
    o1 = _ask(client, m1, shake, 3).json()["id"]
    o2 = _ask(client, m2, shake, 2).json()["id"]
    assert client.post(f"/shop/orders/{o1}/close", headers=auth(gym.owner), json={"method": "cash"}).status_code == 200
    short = client.post(f"/shop/orders/{o2}/close", headers=auth(gym.owner), json={"method": "cash"})
    assert short.status_code == 409 and "left" in short.json()["detail"]
    assert _stock(db, shake) == 0
    status = db.execute(text("select status from store_orders where id = :i"), {"i": o2}).scalar()
    assert status == "requested"  # still open, staff can decline it
    assert client.post(f"/shop/orders/{o2}/decline", headers=auth(gym.owner)).status_code == 200
    assert client.get("/shop/orders/mine", headers=auth(m2["token"])).json()[0]["status"] == "cancelled"


def test_member_rules_and_isolation(client, gym, platform_token, db):
    shake = _item(client, gym)
    m, other = gym.join("Asha"), gym.join("Ben")
    oid = _ask(client, m, shake).json()["id"]
    # Another member cannot cancel it; staff-only endpoints are closed to members.
    assert client.post(f"/shop/orders/{oid}/cancel", headers=auth(other["token"])).status_code == 409
    assert client.post(f"/shop/orders/{oid}/close", headers=auth(m["token"]), json={"method": "cash"}).status_code == 403
    assert client.get("/shop/orders", headers=auth(m["token"])).status_code == 403
    # Staff cannot raise requests.
    assert client.post("/shop/orders", headers=auth(gym.trainer), json={"items": [{"item_id": shake, "qty": 1}]}).status_code == 403
    # Another gym cannot see or close it.
    from .conftest import Gym
    foreign = Gym(client, platform_token)
    assert client.get("/shop/orders", headers=auth(foreign.owner)).json() == []
    assert client.post(f"/shop/orders/{oid}/close", headers=auth(foreign.owner), json={"method": "cash"}).status_code == 404
    assert client.post(f"/shop/orders/{oid}/cancel", headers=auth(m["token"])).status_code == 200
    assert client.post(f"/shop/orders/{oid}/close", headers=auth(gym.owner), json={"method": "cash"}).status_code == 409


def test_open_request_limit_and_bad_input(client, gym):
    shake = _item(client, gym, stock=100)
    m = gym.join()
    for _ in range(5):
        assert _ask(client, m, shake, 1).status_code == 201
    assert _ask(client, m, shake, 1).status_code == 429
    assert client.post("/shop/orders", headers=auth(gym.join("Zed")["token"]), json={"items": [{"item_id": str(uuid.uuid4()), "qty": 1}]}).status_code == 404
    assert client.post("/shop/orders", headers=auth(m["token"]), json={"items": [{"item_id": shake, "qty": 0}]}).status_code == 422
    assert client.post("/shop/checkout", headers=auth(m["token"]), json={"items": [{"item_id": shake, "qty": 1}]}).status_code in (404, 405)


def test_shop_shelves_are_switched_per_gym(client, gym, platform_token):
    # Only the fridge is on by default; other shelves need the Veltrix team.
    r = client.post("/shop/inventory", headers=auth(gym.owner), json={"name": "Whey 1kg", "price_inr": 2500, "stock": 4, "section": "supplements"})
    assert r.status_code == 403
    on = client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"supplements": True}})
    assert on.status_code == 200, on.text
    whey = _item(client, gym, "Whey 1kg", 2500, 4, "supplements")
    water = _item(client, gym, "Water", 20, 9)
    m = gym.join()
    assert {s["key"] for s in client.get("/shop/sections", headers=auth(m["token"])).json()} == {"store", "supplements"}
    assert {i["name"] for i in client.get("/shop/items", headers=auth(m["token"])).json()} == {"Whey 1kg", "Water"}
    # Switch the shelf off again: items vanish and can no longer be requested.
    client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"supplements": False}})
    assert {i["name"] for i in client.get("/shop/items", headers=auth(m["token"])).json()} == {"Water"}
    assert _ask(client, m, whey, 1).status_code == 404
    assert _ask(client, m, water, 1).status_code == 201
    # With every shelf off the whole shop is closed.
    client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"store": False}})
    assert client.get("/shop/items", headers=auth(m["token"])).status_code == 403
    assert client.get("/shop/orders", headers=auth(gym.owner)).status_code == 403


def test_promotions_module_hides_offers(client, gym, platform_token):
    assert client.get("/gym/offers", headers=auth(gym.owner)).status_code == 200
    client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"promotions": False}})
    assert client.get("/gym/offers", headers=auth(gym.owner)).status_code == 403
    assert client.get("/gym/plans", headers=auth(gym.owner)).status_code == 200


def _png_data_url(size=300):
    buf = io.BytesIO()
    Image.new("RGB", (size, size), "white").save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_upi_details_and_scanner_image(client, gym):
    m = gym.join()
    assert client.get("/gym/pay", headers=auth(m["token"])).json()["enabled"] is False
    assert client.put("/gym/pay", headers=auth(gym.owner), json={"upi_id": "not a upi", "upi_name": "X"}).status_code == 422
    assert client.put("/gym/pay", headers=auth(gym.owner), json={"upi_id": "IronTemple@okhdfc", "upi_name": "Iron Temple"}).status_code == 200
    assert client.put("/gym/pay", headers=auth(m["token"]), json={"upi_id": "evil@upi"}).status_code == 403
    assert client.put("/gym/pay/qr", headers=auth(gym.owner), json={"data_url": "data:text/html;base64,PGI+"}).status_code in (400, 422)
    assert client.put("/gym/pay/qr", headers=auth(gym.owner), json={"data_url": _png_data_url()}).status_code == 200
    pay = client.get("/gym/pay", headers=auth(m["token"])).json()
    assert pay["upi_id"] == "irontemple@okhdfc" and pay["enabled"] and pay["qr_image"].startswith("data:image/png;base64,")
    assert client.delete("/gym/pay/qr", headers=auth(gym.owner)).status_code == 200
    assert client.get("/gym/pay", headers=auth(m["token"])).json()["qr_image"] is None


def test_erasing_a_member_removes_their_requests(client, gym, db):
    shake = _item(client, gym)
    m = gym.join()
    _ask(client, m, shake, 1)
    r = client.post(f"/members/{m['id']}/erase", headers=auth(gym.owner), json={"confirm": True})
    assert r.status_code == 200, r.text
    assert db.execute(text("select count(*) from store_orders where member_id = :u"), {"u": m["id"]}).scalar() == 0


# ---------------------------------------------------------------- delete

def test_owner_can_delete_unsold_things_but_not_sold_packages(client, gym):
    plan = {"name": "Trial week", "kind": "membership", "duration_unit": "days", "duration_value": 7, "price_inr": 300}
    r = client.post("/gym/plans", headers=auth(gym.owner), json=plan)
    assert r.status_code == 201, r.text
    spare = r.json()["id"]
    assert client.delete(f"/gym/plans/{spare}", headers=auth(gym.trainer)).status_code == 403
    assert client.delete(f"/gym/plans/{spare}", headers=auth(gym.owner)).status_code == 200
    assert client.delete(f"/gym/plans/{spare}", headers=auth(gym.owner)).status_code == 404
    # A package that has been bought stays, with a message that points at Hide.
    m = gym.join()
    monthly = gym.plans["Monthly"]["id"]
    assert client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": monthly, "method": "cash"}).status_code in (200, 201)
    sold = client.delete(f"/gym/plans/{monthly}", headers=auth(gym.owner))
    assert sold.status_code == 409 and "Hide" in sold.json()["detail"]
    assert monthly in {p["id"] for p in client.get("/gym/plans", headers=auth(gym.owner)).json()}


def test_owner_can_delete_items_offers_and_challenges(client, gym):
    shake = _item(client, gym)
    assert client.delete(f"/shop/inventory/{shake}", headers=auth(gym.trainer)).status_code == 403
    assert client.delete(f"/shop/inventory/{shake}", headers=auth(gym.owner)).status_code == 200
    assert client.delete(f"/shop/inventory/{shake}", headers=auth(gym.owner)).status_code == 404
    o = client.post("/gym/offers", headers=auth(gym.owner), json={"name": "Diwali", "kind": "percent_off", "value": 10}).json()["id"]
    assert client.delete(f"/gym/offers/{o}", headers=auth(gym.owner)).status_code == 200
    assert client.get("/gym/offers", headers=auth(gym.owner)).json() == []
    ch = client.post("/gym/challenges", headers=auth(gym.owner), json={
        "name": "Visit", "kind": "visits", "target": 1, "starts_on": "2026-11-01", "ends_on": "2026-11-30", "reward_text": "x"}).json()["id"]
    assert client.delete(f"/gym/challenges/{ch}", headers=auth(gym.owner)).status_code == 200


def test_reward_with_a_member_waiting_cannot_be_deleted(client, gym, db):
    rid = client.get("/gym/rewards", headers=auth(gym.owner)).json()[0]["id"]
    m = gym.join()
    db.execute(text("insert into member_rewards (tenant_id, user_id, reward_id, cycle, earned_on, status) values (:t, :u, :r, 1, current_date, 'earned')"),
               {"t": gym.id, "u": m["id"], "r": rid})
    db.commit()
    r = client.delete(f"/gym/rewards/{rid}", headers=auth(gym.owner))
    assert r.status_code == 409
    db.execute(text("delete from member_rewards where reward_id = :r"), {"r": rid})
    db.commit()
    assert client.delete(f"/gym/rewards/{rid}", headers=auth(gym.owner)).status_code == 200


def test_platform_deletes_only_a_closed_gym_with_its_code(client, platform_token, db):
    from .conftest import Gym
    g = Gym(client, platform_token)
    g.join()
    url = f"/platform/gyms/{g.id}"
    assert client.request("DELETE", url, headers=auth(g.owner), json={"confirm_code": g.code}).status_code in (401, 403)
    assert client.request("DELETE", url, headers=auth(platform_token), json={"confirm_code": g.code}).status_code == 409  # not closed
    assert client.post(f"{url}/lifecycle", headers=auth(platform_token), json={"action": "close"}).status_code == 200
    assert client.request("DELETE", url, headers=auth(platform_token), json={"confirm_code": "wrong"}).status_code == 422
    assert client.request("DELETE", url, headers=auth(platform_token), json={"confirm_code": g.code.upper()}).status_code == 200
    assert db.execute(text("select count(*) from tenants where id = :i"), {"i": g.id}).scalar() == 0
    assert db.execute(text("select count(*) from users where tenant_id = :i"), {"i": g.id}).scalar() == 0
    assert client.get("/gym/plans", headers=auth(g.owner)).status_code in (401, 403)
