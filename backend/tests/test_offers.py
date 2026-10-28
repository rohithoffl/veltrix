"""Packages (months, free months, benefits) and time-limited offers."""
from datetime import date, timedelta

from app.services.offers import add_months, period_end

from .conftest import auth


def test_calendar_months():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    plan = {"duration_months": 12, "duration_days": 360}
    # 12 months + 2 free, starting 1 Nov 2026, covers up to 31 Dec 2027.
    assert period_end(date(2026, 11, 1), plan, 2) == date(2027, 12, 31)
    day_plan = {"duration_months": None, "duration_days": 15}
    assert period_end(date(2026, 11, 1), day_plan, 0, 5) == date(2026, 11, 20)


def _make_plan(client, gym, **kw):
    body = {"name": "Annual + 2 free", "kind": "membership", "duration_unit": "months", "duration_value": 12,
            "bonus_months": 2, "price_inr": 13000, "benefits": ["4 guest passes", " ", "Free locker"], **kw}
    r = client.post("/gym/plans", headers=auth(gym.owner), json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_plan_with_free_months_and_benefits(client, gym):
    pid = _make_plan(client, gym)
    plan = next(p for p in client.get("/gym/plans", headers=auth(gym.owner)).json() if p["id"] == pid)
    assert plan["length"] == "12 months" and plan["bonus"] == "2 months free"
    assert plan["benefits"] == ["4 guest passes", "Free locker"]
    m = gym.join()
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pid, "method": "upi"}).json()
    start = date.fromisoformat(r["subscription"]["starts_on"])
    assert date.fromisoformat(r["subscription"]["ends_on"]) == add_months(start, 14) - timedelta(days=1)
    assert r["description"] == "Annual + 2 free (12 months) + 2 months free"
    assert r["amount_paise"] == 1300000


def test_bonus_offer_stacks_with_plan_bonus(client, gym):
    pid = _make_plan(client, gym)
    o = client.post("/gym/offers", headers=auth(gym.owner), json={
        "name": "Diwali", "kind": "bonus_months", "value": 1, "plan_ids": [pid],
        "valid_from": date.today().isoformat(), "valid_until": (date.today() + timedelta(days=10)).isoformat()}).json()["id"]
    q = client.get(f"/gym/plans/{pid}/quote?offer_id={o}", headers=auth(gym.owner)).json()
    assert q["bonus_months"] == 3 and q["price_inr"] == 13000
    m = gym.join()
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pid, "method": "cash", "offer_id": o}).json()
    start = date.fromisoformat(r["subscription"]["starts_on"])
    assert date.fromisoformat(r["subscription"]["ends_on"]) == add_months(start, 15) - timedelta(days=1)
    assert r["description"] == "Annual + 2 free (12 months) + 2 months free, Diwali: 1 month free"
    offers = client.get("/gym/offers", headers=auth(gym.owner)).json()
    assert offers[0]["times_used"] == 1 and offers[0]["state"] == "live"


def test_discount_offers(client, gym):
    monthly = gym.plans["Monthly"]["id"]
    pct = client.post("/gym/offers", headers=auth(gym.owner), json={"name": "Student", "kind": "percent_off", "value": 20}).json()["id"]
    flat = client.post("/gym/offers", headers=auth(gym.owner), json={"name": "Referral", "kind": "flat_off", "value": 300}).json()["id"]
    m = gym.join()
    a = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": monthly, "method": "cash", "offer_id": pct}).json()
    b = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": monthly, "method": "cash", "offer_id": flat}).json()
    assert a["amount_paise"] == 120000 and b["amount_paise"] == 120000


def test_offer_rules_are_enforced(client, gym):
    monthly = gym.plans["Monthly"]["id"]
    pt = gym.plans["PT: 12 sessions / month"]["id"]
    ended = client.post("/gym/offers", headers=auth(gym.owner), json={
        "name": "Old", "kind": "bonus_days", "value": 7, "valid_until": (date.today() - timedelta(days=1)).isoformat()}).json()["id"]
    all_memberships = client.post("/gym/offers", headers=auth(gym.owner), json={"name": "All", "kind": "bonus_days", "value": 7}).json()["id"]
    m = gym.join()
    body = {"member_id": m["id"], "plan_id": monthly, "method": "cash"}
    assert client.post("/billing/payments", headers=auth(gym.owner), json={**body, "offer_id": ended}).status_code == 409
    # An offer with no plans chosen applies to memberships, not personal training.
    assert client.post("/billing/payments", headers=auth(gym.owner), json={**body, "plan_id": pt, "offer_id": all_memberships}).status_code == 409
    assert client.post("/gym/offers", headers=auth(gym.owner), json={"name": "Too much", "kind": "percent_off", "value": 95}).status_code == 422
    # Members see only live offers for each plan.
    plans = client.get("/billing/me", headers=auth(m["token"])).json()["plans"]
    monthly_offers = [o["name"] for p in plans if p["id"] == monthly for o in p["offers"]]
    assert monthly_offers == ["All"]


def test_offers_are_private_to_each_gym(client, gym, platform_token):
    from .conftest import Gym

    other = Gym(client, platform_token)
    oid = client.post("/gym/offers", headers=auth(gym.owner), json={"name": "Mine", "kind": "bonus_days", "value": 7}).json()["id"]
    m = other.join()
    r = client.post("/billing/payments", headers=auth(other.owner), json={"member_id": m["id"], "plan_id": other.plans["Monthly"]["id"], "method": "cash", "offer_id": oid})
    assert r.status_code == 409
    assert client.put(f"/gym/offers/{oid}", headers=auth(other.owner), json={"name": "Hijack", "kind": "bonus_days", "value": 1}).status_code == 404


def test_online_payment_keeps_the_offer_it_was_sold_with(client, gym, db):
    """The webhook uses the bonus stored at checkout, even if the owner ends the offer before Razorpay confirms."""
    from sqlalchemy import text

    from .test_billing import _event, _signed

    m = gym.join()
    monthly = gym.plans["Monthly"]["id"]
    db.execute(text("""
        insert into payments (tenant_id, user_id, purpose, method, amount_paise, plan_id, razorpay_order_id, description, bonus_months)
        values (:t, :u, 'membership', 'razorpay', 150000, :p, 'order_offer_1', 'Monthly + Diwali', 1)
    """), {"t": gym.id, "u": m["id"], "p": monthly})
    db.commit()
    assert _signed(client, _event("order_offer_1", 150000, "pay_offer_1")).json()["status"] == "paid"
    row = db.execute(text("select starts_on, ends_on, bonus_label from subscriptions where user_id = :u"), {"u": m["id"]}).mappings().first()
    assert row["ends_on"] == add_months(row["starts_on"], 2) - timedelta(days=1)
    assert row["bonus_label"] == "1 month free"
