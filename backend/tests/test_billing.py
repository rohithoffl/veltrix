import hashlib
import hmac
import json
from datetime import date, timedelta

from sqlalchemy import text

from app.services.billing import charge_for, financial_year

from .conftest import auth


def test_financial_year():
    assert financial_year(date(2026, 4, 1)) == "2026-27"
    assert financial_year(date(2027, 3, 31)) == "2026-27"


def test_gst_maths():
    inclusive = {"gstin": "29ABCDE1234F1Z5", "gst_rate": 18, "prices_include_gst": True}
    assert charge_for(1500, inclusive) == {"taxable": 127119, "tax": 22881, "total": 150000, "rate": 18.0}
    exclusive = {**inclusive, "prices_include_gst": False}
    assert charge_for(1500, exclusive)["total"] == 177000
    unregistered = {**inclusive, "gstin": ""}
    assert charge_for(1500, unregistered) == {"taxable": 150000, "tax": 0, "total": 150000, "rate": 0.0}


def test_front_desk_signup_with_payment_creates_subscription_and_invoice(client, gym):
    plan = gym.plans["Quarterly"]
    r = client.post("/members", headers=auth(gym.owner), json={
        "full_name": "Rahul Verma", "phone": gym.next_phone(), "plan_id": plan["id"], "method": "upi", "reference": "UPI123"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body["pin"]) == 4  # generated, shown once
    sub = body["payment"]["subscription"]
    from app.services.offers import add_months

    start = date.fromisoformat(sub["starts_on"])
    assert date.fromisoformat(sub["ends_on"]) == add_months(start, 3) - timedelta(days=1)
    assert body["payment"]["invoice"]["number"].startswith("VX/")
    detail = client.get(f"/members/{body['id']}", headers=auth(gym.owner)).json()
    assert detail["status"]["membership"]["active"] is True


def test_renewal_starts_after_current_membership(client, gym):
    m = gym.join()
    monthly = gym.plans["Monthly"]
    first = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": monthly["id"], "method": "cash"}).json()
    second = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": monthly["id"], "method": "cash"}).json()
    assert date.fromisoformat(second["subscription"]["starts_on"]) == date.fromisoformat(first["subscription"]["ends_on"]) + timedelta(days=1)


def test_invoice_numbers_are_sequential_and_pdf_downloads(client, gym):
    client.put("/gym/settings", headers=auth(gym.owner), json={
        "name": "Iron Temple", "gstin": "29ABCDE1234F1Z5", "gst_rate": 18, "prices_include_gst": True,
        "invoice_prefix": "IT", "timezone": "Asia/Kolkata", "autopilot_plans": True})
    m = gym.join()
    numbers = []
    for _ in range(3):
        r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "card"})
        numbers.append(r.json()["invoice"]["number"])
    seqs = [int(n.split("/")[-1]) for n in numbers]
    assert seqs == [seqs[0], seqs[0] + 1, seqs[0] + 2] and numbers[0].startswith("IT/")
    inv_id = client.get("/billing/me", headers=auth(m["token"])).json()["payments"][0]["invoice_id"]
    pdf = client.get(f"/billing/invoices/{inv_id}.pdf", headers=auth(m["token"]))
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # Another member can't download it.
    other = gym.join(name="Other")
    assert client.get(f"/billing/invoices/{inv_id}.pdf", headers=auth(other["token"])).status_code == 404


def test_discounted_payment(client, gym):
    m = gym.join()
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash", "amount_inr": 1200})
    assert r.json()["amount_paise"] == 120000


def test_member_list_filters_and_reminders(client, gym, db):
    expiring = gym.join(name="Expiring Soon")
    lapsed = gym.join(name="Lapsed Member")
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": expiring["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash",
                                                                     "starts_on": (date.today() - timedelta(days=27)).isoformat()})
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": lapsed["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash",
                                                                     "starts_on": (date.today() - timedelta(days=40)).isoformat()})
    lst = client.get("/members?status=expiring", headers=auth(gym.owner)).json()
    assert [x["full_name"] for x in lst["items"]] == ["Expiring Soon"]
    assert lst["items"][0]["phone"].endswith(expiring["phone"][-4:]) and expiring["phone"] not in lst["items"][0]["phone"]
    rem = client.get("/reminders/renewals", headers=auth(gym.owner)).json()
    names = {r["full_name"]: r for r in rem}
    assert set(names) == {"Expiring Soon", "Lapsed Member"}
    assert names["Expiring Soon"]["whatsapp_url"].startswith(f"https://wa.me/91{expiring['phone']}?text=")


def test_dashboard_overview_and_drilldowns(client, gym):
    m = gym.join()
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "upi"})
    ov = client.get("/dashboard/overview", headers=auth(gym.owner)).json()
    assert ov["kpi"]["active_members"] == 1 and ov["kpi"]["revenue_month_paise"] == 150000
    assert len(ov["revenue"]) == 12 and len(ov["checkins"]) == 30
    month = ov["revenue"][-1]["key"]
    drill = client.get(f"/dashboard/drill/revenue?key={month}", headers=auth(gym.owner)).json()
    assert drill["rows"][0]["amount_paise"] == 150000
    plan = client.get("/dashboard/drill/plan?key=Monthly", headers=auth(gym.owner)).json()
    assert plan["rows"][0]["full_name"] == "Priya"
    assert client.get("/dashboard/drill/revenue?key=bad", headers=auth(gym.owner)).status_code == 400


# ---------------------------------------------------------------- Razorpay webhook

def _signed(client, payload: dict):
    body = json.dumps(payload).encode()
    sig = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
    return client.post("/payments/webhook", content=body, headers={"x-razorpay-signature": sig, "content-type": "application/json"})


def _event(order_id, amount, pay_id="pay_1"):
    return {"event": "payment.captured", "payload": {"payment": {"entity": {"id": pay_id, "order_id": order_id, "amount": amount}}}}


def _pending(db, gym, member_id, purpose, amount_paise, items=None, plan_id=None):
    order = f"order_{purpose}_{member_id[:8]}_{amount_paise}"
    db.execute(text("""
        insert into payments (tenant_id, user_id, purpose, method, amount_paise, items, plan_id, razorpay_order_id, description)
        values (:t, :u, :p, 'razorpay', :a, cast(:i as jsonb), :pl, :o, 'test')
    """), {"t": gym.id, "u": member_id, "p": purpose, "a": amount_paise, "i": json.dumps(items or []), "pl": plan_id, "o": order})
    db.commit()
    return order


def test_webhook_rejects_bad_signature(client):
    r = client.post("/payments/webhook", content=b"{}", headers={"x-razorpay-signature": "nope"})
    assert r.status_code == 400


def test_webhook_membership_payment_is_applied_once(client, gym, db):
    m = gym.join()
    order = _pending(db, gym, m["id"], "membership", 150000, plan_id=gym.plans["Monthly"]["id"])
    assert _signed(client, _event(order, 150000)).json()["status"] == "paid"
    assert _signed(client, _event(order, 150000)).json()["status"] == "already_processed"
    subs = db.execute(text("select count(*) from subscriptions where user_id = :u"), {"u": m["id"]}).scalar()
    invoices = db.execute(text("select count(*) from invoices where user_id = :u"), {"u": m["id"]}).scalar()
    assert subs == 1 and invoices == 1


def test_webhook_amount_mismatch(client, gym, db):
    m = gym.join()
    order = _pending(db, gym, m["id"], "membership", 150000, plan_id=gym.plans["Monthly"]["id"])
    assert _signed(client, _event(order, 100)).json()["status"] == "amount_mismatch"


def test_webhook_fridge_stock_and_shortfall(client, gym, db):
    item = client.post("/shop/inventory", headers=auth(gym.owner), json={"name": "Whey Shake", "price_inr": 120, "stock": 1}).json()["id"]
    a, b = gym.join(name="A"), gym.join(name="B")
    line = [{"item_id": item, "qty": 1, "name": "Whey Shake", "unit_price_inr": 120}]
    o1 = _pending(db, gym, a["id"], "fridge", 12000, items=line)
    o2 = _pending(db, gym, b["id"], "fridge", 12000, items=line)
    assert _signed(client, _event(o1, 12000, "pay_a")).json()["status"] == "paid"
    # Second buyer of the last item: no stock left, so the payment is refunded (fails here: no API keys in tests).
    assert _signed(client, _event(o2, 12000, "pay_b")).json()["status"] == "refund_failed"
    stock = db.execute(text("select stock from inventory_items where id = :i"), {"i": item}).scalar()
    assert stock == 0


def test_online_checkout_is_off_without_keys(client, gym):
    m = gym.join()
    r = client.post("/billing/checkout", headers=auth(m["token"]), json={"plan_id": gym.plans["Monthly"]["id"]})
    assert r.status_code == 503


def test_invoice_date_uses_gym_timezone(client, gym, db):
    """A payment at 00:30 IST is 19:00 UTC the previous day; the invoice must carry the IST date."""
    from datetime import datetime, timezone

    m = gym.join()
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    pid = r.json()["payment_id"]
    db.execute(text("delete from invoices where payment_id = :p"), {"p": pid})
    db.execute(text("update payments set paid_at = :t where id = :p"), {"t": datetime(2026, 10, 26, 19, 0, tzinfo=timezone.utc), "p": pid})
    db.commit()
    from app.services.billing import issue_invoice

    issue_invoice(db, gym.id, pid)
    db.commit()
    issued = db.execute(text("select issued_on from invoices where payment_id = :p"), {"p": pid}).scalar()
    assert issued == date(2026, 10, 27)
