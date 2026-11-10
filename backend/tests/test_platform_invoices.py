"""Invoices Veltrix issues to a gym: numbering, GST, PDF, WhatsApp link, paying, cancelling."""
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.services.veltrix_invoice import financial_year, wa_number

from .conftest import auth

GSTIN = "33ABCDE1234F1Z5"
LINES = [{"description": "Veltrix Pro, 1 month", "qty": 1, "unit_price_inr": 1499},
         {"description": "One-time setup", "qty": 1, "unit_price_inr": 5000}]


@pytest.fixture()
def vx_gym(client, gym, platform_token):
    """A gym with a phone number, and Veltrix's business details put back to 'no GSTIN' afterwards."""
    r = client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"phone": "98765 43210"})
    assert r.status_code == 200, r.text
    yield gym
    client.put("/platform/business", headers=auth(platform_token), json={"gstin": "", "gst_rate": 18, "invoice_prefix": "VX", "upi_id": ""})


def _make(client, token, gym, **body):
    r = client.post(f"/platform/gyms/{gym.id}/invoices", headers=auth(token), json={"lines": LINES, **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_financial_year_and_phone_helpers():
    assert financial_year(date(2026, 3, 31)) == "25-26"
    assert financial_year(date(2026, 4, 1)) == "26-27"
    assert wa_number("98765 43210") == "919876543210"
    assert wa_number("+91 98765-43210") == "919876543210"
    assert wa_number("098765 43210") == "919876543210"
    assert wa_number("") is None and wa_number("12345") is None


def test_invoice_without_gst_for_setup_and_first_month(client, vx_gym, platform_token):
    out = _make(client, platform_token, vx_gym, kind="subscription", period_from="2026-11-10", period_to="2026-12-09")
    assert re.fullmatch(r"VX/\d\d-\d\d/\d{4}", out["number"])
    assert out["total_paise"] == (1499 + 5000) * 100 and out["status"] == "issued"
    inv = client.get(f"/platform/invoices/{out['id']}", headers=auth(platform_token)).json()
    assert inv["tax_paise"] == 0 and inv["gst_rate"] == 0
    assert inv["bill_to_name"] == "Iron Temple" and inv["bill_to_phone"] == "98765 43210"  # the gym's own saved details
    assert [ln["amount_paise"] for ln in inv["lines"]] == [149900, 500000]
    share = out["share"]
    assert share["whatsapp_url"].startswith("https://wa.me/919876543210?text=")
    assert out["number"] in share["message"] and "6,499.00" in share["message"]
    assert share["message"].startswith("Hi Owner,")  # greets the gym's owner, not the first word of the gym's name


def test_pdf_by_team_and_by_signed_link(client, vx_gym, platform_token):
    out = _make(client, platform_token, vx_gym, notes="Welcome aboard")
    r = client.get(f"/platform/invoices/{out['id']}.pdf", headers=auth(platform_token))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    path = out["share"]["url"].split("/public/")[1]
    assert client.get(f"/public/{path}").content.startswith(b"%PDF")  # opens without signing in
    assert client.get("/public/veltrix-invoices/not-a-token.pdf").status_code == 404
    # Switching the links off stops the ones already sent; a fresh one works.
    assert client.post(f"/platform/invoices/{out['id']}/revoke-links", headers=auth(platform_token)).status_code == 200
    assert client.get(f"/public/{path}").status_code == 404
    fresh = client.post(f"/platform/invoices/{out['id']}/share", headers=auth(platform_token)).json()["url"]
    assert client.get("/public/" + fresh.split("/public/")[1]).status_code == 200


def test_member_invoice_links_do_not_open_veltrix_invoices(client, vx_gym, platform_token):
    from app.services.invoice_share import make_invoice_token
    out = _make(client, platform_token, vx_gym)
    assert client.get(f"/public/veltrix-invoices/{make_invoice_token(out['id'], 0)}.pdf").status_code == 404


def test_gst_needs_a_gstin_then_adds_tax(client, vx_gym, platform_token):
    r = client.post(f"/platform/gyms/{vx_gym.id}/invoices", headers=auth(platform_token), json={"lines": LINES, "gst_rate": 18})
    assert r.status_code == 422 and "GSTIN" in r.json()["detail"]
    assert client.put("/platform/business", headers=auth(platform_token), json={"gstin": GSTIN, "name": "Veltrix Labs"}).status_code == 200

    out = _make(client, platform_token, vx_gym)  # the default rate (18%) now applies
    inv = client.get(f"/platform/invoices/{out['id']}", headers=auth(platform_token)).json()
    assert inv["taxable_paise"] == 649900 and inv["tax_paise"] == 116982 and inv["total_paise"] == 766882
    assert inv["seller"]["name"] == "Veltrix Labs" and inv["seller"]["gstin"] == GSTIN
    assert client.get(f"/platform/invoices/{out['id']}.pdf", headers=auth(platform_token)).content.startswith(b"%PDF")

    inter = _make(client, platform_token, vx_gym, igst=True, bill_to_gstin="29ABCDE1234F1Z5")
    assert client.get(f"/platform/invoices/{inter['id']}.pdf", headers=auth(platform_token)).status_code == 200

    # Changing Veltrix's details later never rewrites an invoice already issued.
    client.put("/platform/business", headers=auth(platform_token), json={"name": "Something Else"})
    assert client.get(f"/platform/invoices/{out['id']}", headers=auth(platform_token)).json()["seller"]["name"] == "Veltrix Labs"
    client.put("/platform/business", headers=auth(platform_token), json={"name": "Veltrix"})


def test_free_trial_invoice_is_zero_and_already_paid(client, vx_gym, platform_token, db):
    out = _make(client, platform_token, vx_gym, kind="trial", lines=[{"description": "Free trial, 14 days", "qty": 1, "unit_price_inr": 0}])
    assert out["total_paise"] == 0 and out["status"] == "paid"
    assert db.execute(text("select count(*) from platform_payments where tenant_id = :t"), {"t": vx_gym.id}).scalar() == 0


def test_numbers_run_in_order_without_gaps(client, vx_gym, platform_token):
    a, b = _make(client, platform_token, vx_gym)["number"], _make(client, platform_token, vx_gym)["number"]
    assert a.rsplit("/", 1)[0] == b.rsplit("/", 1)[0] and int(b.rsplit("/", 1)[1]) == int(a.rsplit("/", 1)[1]) + 1
    far = _make(client, platform_token, vx_gym, issued_on=str(date.today() + timedelta(days=400)))["number"]
    assert far.split("/")[1] != a.split("/")[1] and far.endswith("/0001")  # a new financial year starts again at 1


def test_mark_paid_records_the_payment_and_moves_paid_until(client, vx_gym, platform_token, db):
    out = _make(client, platform_token, vx_gym, period_from="2026-11-10", period_to="2026-12-09")
    r = client.post(f"/platform/invoices/{out['id']}/mark-paid", headers=auth(platform_token), json={"method": "upi", "reference": "UTR123"})
    assert r.status_code == 200, r.text
    pay = db.execute(text("select amount_inr, method, reference, note from platform_payments where tenant_id = :t"), {"t": vx_gym.id}).mappings().one()
    assert pay["amount_inr"] == 6499 and pay["method"] == "upi" and pay["reference"] == "UTR123" and out["number"] in pay["note"]
    assert str(db.execute(text("select paid_until from tenants where id = :t"), {"t": vx_gym.id}).scalar()) == "2026-12-09"
    inv = client.get(f"/platform/invoices/{out['id']}", headers=auth(platform_token)).json()
    assert inv["status"] == "paid" and inv["payment_id"] == r.json()["payment_id"]
    # A paid invoice can't be paid twice or cancelled.
    assert client.post(f"/platform/invoices/{out['id']}/mark-paid", headers=auth(platform_token), json={}).status_code == 409
    assert client.post(f"/platform/invoices/{out['id']}/void", headers=auth(platform_token), json={"reason": "mistake"}).status_code == 409
    assert db.execute(text("select count(*) from platform_payments where tenant_id = :t"), {"t": vx_gym.id}).scalar() == 1


def test_cancelling_an_unpaid_invoice_switches_off_its_link(client, vx_gym, platform_token):
    out = _make(client, platform_token, vx_gym)
    path = out["share"]["url"].split("/public/")[1]
    assert client.post(f"/platform/invoices/{out['id']}/void", headers=auth(platform_token), json={"reason": "wrong amount"}).status_code == 200
    assert client.get(f"/public/{path}").status_code == 404
    assert client.post(f"/platform/invoices/{out['id']}/share", headers=auth(platform_token)).status_code == 409
    assert client.post(f"/platform/invoices/{out['id']}/mark-paid", headers=auth(platform_token), json={}).status_code == 409
    assert client.post(f"/platform/invoices/{out['id']}/void", headers=auth(platform_token), json={"reason": "again"}).status_code == 409
    listed = client.get("/platform/invoices?status=void", headers=auth(platform_token)).json()
    assert out["id"] in [i["id"] for i in listed]  # kept, not deleted


def test_only_the_veltrix_team_can_use_it(client, vx_gym, platform_token):
    out = _make(client, platform_token, vx_gym)
    for method, path in (("get", "/platform/invoices"), ("get", f"/platform/gyms/{vx_gym.id}/invoices"), ("get", f"/platform/invoices/{out['id']}.pdf"),
                         ("get", "/platform/business"), ("post", f"/platform/invoices/{out['id']}/share")):
        assert getattr(client, method)(path).status_code in (401, 403)
        assert getattr(client, method)(path, headers=auth(vx_gym.owner)).status_code in (401, 403)
    assert client.post(f"/platform/gyms/{vx_gym.id}/invoices", headers=auth(vx_gym.owner), json={"lines": LINES}).status_code in (401, 403)
    mine = client.get(f"/platform/gyms/{vx_gym.id}/invoices", headers=auth(platform_token)).json()
    assert [i["id"] for i in mine] == [out["id"]]


def test_bad_input_is_refused(client, vx_gym, platform_token):
    h = auth(platform_token)
    url = f"/platform/gyms/{vx_gym.id}/invoices"
    assert client.post(url, headers=h, json={"lines": []}).status_code == 422
    assert client.post(url, headers=h, json={"lines": [{"description": "", "unit_price_inr": 10}]}).status_code == 422
    assert client.post(url, headers=h, json={"lines": [{"description": "x", "unit_price_inr": -1}]}).status_code == 422
    assert client.post(url, headers=h, json={"lines": LINES, "issued_on": "2026-11-10", "due_on": "2026-11-01"}).status_code == 422
    assert client.post(url, headers=h, json={"lines": LINES, "period_from": "2026-12-01", "period_to": "2026-11-01"}).status_code == 422
    assert client.post(url, headers=h, json={"lines": LINES, "igst": True}).status_code == 422  # no GST rate to apply
    assert client.post(url, headers=h, json={"lines": [{"description": "x", "sac": "12ab", "unit_price_inr": 1}]}).status_code == 422
    assert client.post("/platform/gyms/00000000-0000-0000-0000-000000000000/invoices", headers=h, json={"lines": LINES}).status_code == 404
    assert client.put("/platform/business", headers=h, json={"invoice_prefix": "toolong"}).status_code == 422
    assert client.put("/platform/business", headers=h, json={"gstin": "NOTAGSTIN"}).status_code == 422
    assert client.put("/platform/business", headers=h, json={}).status_code == 400


def test_business_details_are_saved_and_printed(client, vx_gym, platform_token):
    h = auth(platform_token)
    r = client.put("/platform/business", headers=h, json={"upi_id": "veltrix@upi", "address": "Chennai, Tamil Nadu", "terms": "Due in 7 days"})
    assert r.status_code == 200 and r.json()["upi_id"] == "veltrix@upi"
    out = _make(client, platform_token, vx_gym)
    assert "pay by UPI to veltrix@upi" in out["share"]["message"]
    inv = client.get(f"/platform/invoices/{out['id']}", headers=h).json()
    assert inv["seller"]["address"] == "Chennai, Tamil Nadu" and inv["seller"]["terms"] == "Due in 7 days"
    client.put("/platform/business", headers=h, json={"address": "", "terms": ""})


def test_invoice_outlives_the_gym(client, gym, platform_token, db):
    out = _make(client, platform_token, gym)
    h = auth(platform_token)
    assert client.post(f"/platform/gyms/{gym.id}/lifecycle", headers=h, json={"action": "close"}).status_code == 200
    assert client.request("DELETE", f"/platform/gyms/{gym.id}", headers=h, json={"confirm_code": gym.code}).status_code == 200
    inv = client.get(f"/platform/invoices/{out['id']}", headers=h).json()
    assert inv["tenant_id"] is None and inv["bill_to_name"] == "Iron Temple"
    assert client.get(f"/platform/invoices/{out['id']}.pdf", headers=h).status_code == 200
    assert client.post(f"/platform/invoices/{out['id']}/mark-paid", headers=h, json={}).status_code == 409
