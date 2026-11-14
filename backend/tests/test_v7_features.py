"""Activities, PT add-on, per-package GST, modules, lifecycle, logos, invoice sharing, support access, 2FA, monitoring."""
import pytest
import base64
import json
import uuid
from datetime import date, timedelta
from io import BytesIO

from PIL import Image
from sqlalchemy import text

from app.security import hash_secret
from app.services import totp
from app.services.monitoring import usage

from .conftest import Gym, auth

GSTIN = "29ABCDE1234F1Z5"


def _gst_gym(client, gym, rate=18):
    r = client.put("/gym/settings", headers=auth(gym.owner), json={
        "name": "Iron Temple", "gstin": GSTIN, "gst_rate": rate, "prices_include_gst": True,
        "invoice_prefix": "IT", "timezone": "Asia/Kolkata", "autopilot_plans": True})
    assert r.status_code == 200, r.text


def _png_data_url(size=(300, 200), color=(200, 30, 30, 255), fmt="PNG") -> str:
    buf = BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size, color if fmt == "PNG" else color[:3]).save(buf, fmt)
    mime = {"PNG": "image/png", "JPEG": "image/jpeg"}[fmt]
    return f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode()


def _plan(client, gym, **over):
    body = {"name": "Zumba batch", "kind": "activity", "activity": "Zumba", "duration_unit": "months",
            "duration_value": 1, "price_inr": 1200, **over}
    r = client.post("/gym/plans", headers=auth(gym.owner), json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------- per-package GST

def test_each_package_has_its_own_gst_rate_and_it_is_frozen_on_the_invoice(client, gym, db):
    _gst_gym(client, gym, 18)
    swim = _plan(client, gym, name="Swimming", activity="Swimming", gst_rate=5, price_inr=2100)
    m = gym.join()
    client.post("/billing/payments", headers=auth(gym.owner), json={
        "member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": swim, "method": "upi"})
    assert r.status_code == 201, r.text
    inv = db.execute(text("select gst_rate, taxable_paise, tax_paise, total_paise from invoices where id = :i"),
                     {"i": r.json()["invoice"]["id"]}).mappings().first()
    assert float(inv["gst_rate"]) == 5.0 and inv["total_paise"] == 210000 and inv["tax_paise"] == 10000
    # Changing the package's rate later never touches the old invoice.
    client.put(f"/gym/plans/{swim}", headers=auth(gym.owner), json={
        "name": "Swimming", "kind": "activity", "activity": "Swimming", "duration_unit": "months", "duration_value": 1,
        "price_inr": 2100, "gst_rate": 18})
    again = db.execute(text("select gst_rate from invoices where id = :i"), {"i": r.json()["invoice"]["id"]}).scalar()
    assert float(again) == 5.0
    plans = {p["name"]: p for p in client.get("/gym/plans", headers=auth(gym.owner)).json()}
    assert plans["Swimming"]["effective_gst_rate"] == 18.0 and plans["Monthly"]["effective_gst_rate"] == 18.0


def test_no_gstin_means_no_gst_whatever_the_package_says(client, gym, db):
    pid = _plan(client, gym, gst_rate=28)
    m = gym.join()
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pid, "method": "cash"})
    assert db.execute(text("select tax_paise from invoices where id = :i"), {"i": r.json()["invoice"]["id"]}).scalar() == 0


# ---------------------------------------------------------------- PT and activities are add-ons

def test_pt_and_activities_need_a_membership_first(client, gym):
    m = gym.join()
    pt = gym.plans["PT: 12 sessions / month"]["id"]
    r = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pt, "method": "cash"})
    assert r.status_code == 409 and "add-on" in r.json()["detail"]
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Annual"]["id"], "method": "cash"})
    assert client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pt, "method": "cash"}).status_code == 201


def test_pt_sessions_are_tracked_against_the_package(client, gym, db):
    m = gym.join()
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Annual"]["id"], "method": "cash"})
    client.post("/billing/payments", headers=auth(gym.owner), json={
        "member_id": m["id"], "plan_id": gym.plans["PT: 12 sessions / month"]["id"], "method": "cash"})
    for _ in range(3):
        db.execute(text("""insert into pt_logs (tenant_id, trainer_id, client_id, duration_minutes)
                           values (:t, :tr, :c, 45)"""), {"t": gym.id, "tr": gym.trainer_id, "c": m["id"]})
    db.commit()
    pt = client.get(f"/members/{m['id']}", headers=auth(gym.owner)).json()["status"]["pt"]
    assert (pt["sessions_total"], pt["sessions_used"], pt["sessions_left"]) == (12, 3, 9)
    mine = client.get("/billing/me", headers=auth(m["token"])).json()["status"]["pt"]
    assert mine["sessions_left"] == 9


def test_activity_package_needs_a_name_and_renews_per_activity(client, gym):
    bad = client.post("/gym/plans", headers=auth(gym.owner), json={
        "name": "Mystery", "kind": "activity", "duration_unit": "months", "duration_value": 1, "price_inr": 500})
    assert bad.status_code == 422
    zumba, mma = _plan(client, gym), _plan(client, gym, name="MMA", activity="MMA")
    m = gym.join()
    pay = lambda pid: client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pid, "method": "cash"}).json()
    pay(gym.plans["Annual"]["id"])
    z, k = pay(zumba), pay(mma)
    # Different activities run side by side, not one after the other.
    assert z["subscription"]["starts_on"] == k["subscription"]["starts_on"]
    z2 = pay(zumba)
    assert date.fromisoformat(z2["subscription"]["starts_on"]) == date.fromisoformat(z["subscription"]["ends_on"]) + timedelta(days=1)
    acts = client.get(f"/members/{m['id']}", headers=auth(gym.owner)).json()["status"]["activities"]
    assert sorted(a["activity"] for a in acts) == ["MMA", "Zumba"]


# ---------------------------------------------------------------- modules per gym

def test_platform_can_switch_a_module_off_for_one_gym(client, gym, platform_token):
    other = Gym(client, platform_token)
    assert client.get("/shop/inventory", headers=auth(gym.owner)).status_code == 200
    r = client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"store": False}})
    assert r.status_code == 200 and r.json()["modules"] == {"store": False}
    assert client.get("/shop/inventory", headers=auth(gym.owner)).status_code == 403
    assert client.post("/billing/store-sale", headers=auth(gym.owner), json={
        "items": [{"item_id": str(uuid.uuid4()), "qty": 1}], "method": "cash"}).status_code == 403
    assert "store" not in client.get("/auth/me", headers=auth(gym.owner)).json()["features"]
    assert client.get("/shop/inventory", headers=auth(other.owner)).status_code == 200  # other gyms unaffected
    client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"store": None}})
    assert client.get("/shop/inventory", headers=auth(gym.owner)).status_code == 200


def test_a_module_can_be_switched_on_for_a_free_gym_and_unknown_names_are_refused(client, platform_token):
    free = Gym(client, platform_token, tier="free")
    assert client.get("/coach/today", headers=auth(free.owner)).status_code == 402
    client.put(f"/platform/gyms/{free.id}/modules", headers=auth(platform_token), json={"modules": {"coaching": True}})
    assert client.get("/coach/today", headers=auth(free.owner)).status_code == 200
    assert client.put(f"/platform/gyms/{free.id}/modules", headers=auth(platform_token),
                      json={"modules": {"nonsense": True}}).status_code == 422


def test_gym_staff_cannot_use_the_platform_endpoints(client, gym):
    for path in (f"/platform/gyms/{gym.id}/modules", f"/platform/gyms/{gym.id}/lifecycle", f"/platform/gyms/{gym.id}/payments"):
        assert client.put(path, headers=auth(gym.owner), json={}).status_code in (403, 405)
    assert client.get("/platform/overview", headers=auth(gym.owner)).status_code == 403
    assert client.post(f"/platform/gyms/{gym.id}/impersonate", headers=auth(gym.owner), json={"reason": "test"}).status_code == 403


# ---------------------------------------------------------------- trial and subscription control

def test_trial_to_paid_lifecycle_and_overview(client, platform_token):
    g = Gym(client, platform_token)
    row = next(x for x in client.get("/platform/gyms?lifecycle=trial", headers=auth(platform_token)).json() if x["id"] == g.id)
    assert row["lifecycle"] == "trial"

    ext = client.post(f"/platform/gyms/{g.id}/lifecycle", headers=auth(platform_token), json={"action": "extend_trial", "days": 7})
    assert ext.status_code == 200, ext.text

    paid_until = (date.today() + timedelta(days=30)).isoformat()
    sub = client.post(f"/platform/gyms/{g.id}/lifecycle", headers=auth(platform_token), json={
        "action": "subscribe", "plan": "growth", "tier": "pro", "monthly_fee_inr": 1999, "paid_until": paid_until})
    assert sub.status_code == 200, sub.text
    assert sub.json()["lifecycle"] == "subscribed"
    assert not any(x["id"] == g.id for x in client.get("/platform/gyms?lifecycle=trial", headers=auth(platform_token)).json())
    assert client.post(f"/platform/gyms/{g.id}/lifecycle", headers=auth(platform_token), json={"action": "extend_trial"}).status_code == 409

    pay = client.post(f"/platform/gyms/{g.id}/payments", headers=auth(platform_token), json={
        "amount_inr": 1999, "period_from": date.today().isoformat(), "period_to": paid_until, "method": "upi", "reference": "UTR1"})
    assert pay.status_code == 201, pay.text
    ov = client.get("/platform/overview", headers=auth(platform_token))
    assert ov.status_code == 200, ov.text


def test_suspending_a_gym_signs_everyone_out(client, platform_token):
    g = Gym(client, platform_token)
    m = g.join()
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 200
    r = client.post(f"/platform/gyms/{g.id}/lifecycle", headers=auth(platform_token), json={"action": "suspend"})
    assert r.status_code == 200 and r.json()["lifecycle"] == "suspended"
    assert client.get("/auth/me", headers=auth(m["token"])).status_code in (401, 403)
    client.post(f"/platform/gyms/{g.id}/lifecycle", headers=auth(platform_token), json={"action": "reactivate"})
    # Old sessions stay dead (the token version was bumped); signing in again works.
    assert client.get("/auth/me", headers=auth(g.owner)).status_code == 401
    fresh = g.staff_login(f"owner@{g.code}.in", "owner-pass-1")
    assert client.get("/auth/me", headers=auth(fresh)).status_code == 200


def test_platform_can_edit_a_gyms_business_settings(client, gym, platform_token):
    r = client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={
        "name": "Iron Temple Koramangala", "gst_rate": 5, "invoice_prefix": "KR", "monthly_fee_inr": 999})
    assert r.status_code == 200, r.text
    s = client.get("/gym/settings", headers=auth(gym.owner)).json()
    assert s["name"] == "Iron Temple Koramangala" and float(s["gst_rate"]) == 5.0 and s["invoice_prefix"] == "KR"


# ---------------------------------------------------------------- logos

def test_logo_is_validated_reencoded_and_served_publicly(client, gym):
    assert client.get(f"/auth/gym/{gym.code}/logo").status_code == 404
    r = client.put("/gym/logo", headers=auth(gym.owner), json={"data_url": _png_data_url((1200, 800))})
    assert r.status_code == 200, r.text
    pub = client.get(f"/auth/gym/{gym.code}")
    assert pub.json()["logo_v"] == r.json()["logo_v"]
    webp = client.get(f"/auth/gym/{gym.code}/logo")
    assert webp.status_code == 200 and webp.headers["content-type"] == "image/webp" and webp.content[:4] == b"RIFF"
    img = Image.open(BytesIO(client.get(f"/auth/gym/{gym.code}/logo?fmt=png").content))
    assert max(img.size) == 512
    assert client.delete("/gym/logo", headers=auth(gym.owner)).status_code == 200
    assert client.get(f"/auth/gym/{gym.code}/logo").status_code == 404


def test_logo_rejects_svg_gif_garbage_and_oversize(client, gym):
    svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>").decode()
    assert client.put("/gym/logo", headers=auth(gym.owner), json={"data_url": svg}).status_code == 422
    fake = "data:image/png;base64," + base64.b64encode(b"not an image at all").decode()
    assert client.put("/gym/logo", headers=auth(gym.owner), json={"data_url": fake}).status_code == 422
    huge = "data:image/png;base64," + base64.b64encode(b"\x89PNG" + b"0" * 1_100_000).decode()
    assert client.put("/gym/logo", headers=auth(gym.owner), json={"data_url": huge}).status_code == 422
    assert client.put("/gym/logo", headers=auth(gym.trainer), json={"data_url": _png_data_url()}).status_code == 403


def test_platform_can_set_a_gyms_logo(client, gym, platform_token):
    r = client.put(f"/platform/gyms/{gym.id}/logo", headers=auth(platform_token), json={"data_url": _png_data_url(color=(10, 90, 200, 255))})
    assert r.status_code == 200, r.text
    assert client.get(f"/auth/gym/{gym.code}/logo").status_code == 200


# ---------------------------------------------------------------- invoice with the gym logo, shared on WhatsApp

def test_onboarding_returns_a_whatsapp_link_for_the_invoice_and_it_can_be_revoked(client, gym):
    client.put("/gym/logo", headers=auth(gym.owner), json={"data_url": _png_data_url()})
    r = client.post("/members", headers=auth(gym.owner), json={
        "full_name": "Rahul Verma", "phone": gym.next_phone(), "plan_id": gym.plans["Quarterly"]["id"], "method": "upi"})
    assert r.status_code == 201, r.text
    share = r.json()["share"]
    assert share["whatsapp_url"].startswith("https://wa.me/91")
    path = "/" + share["url"].split("://", 1)[1].split("/", 1)[1]
    pdf = client.get(path)  # no sign-in needed: the signed link is the key
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    mid = len(path) // 2  # change a character inside the signed payload (the last base64 char of a signature can be slack)
    tampered = path[:mid] + ("A" if path[mid] != "A" else "B") + path[mid + 1:]
    assert client.get(tampered).status_code == 404
    inv_id = r.json()["payment"]["invoice"]["id"]
    assert client.post(f"/billing/invoices/{inv_id}/revoke-links", headers=auth(gym.owner)).status_code == 200
    assert client.get(path).status_code == 404
    again = client.post(f"/billing/invoices/{inv_id}/share", headers=auth(gym.owner)).json()
    assert client.get("/" + again["url"].split("://", 1)[1].split("/", 1)[1]).status_code == 200


def test_trainer_onboarding_gets_no_invoice_link_and_cannot_share(client, gym):
    r = client.post("/members", headers=auth(gym.trainer), json={
        "full_name": "Asha", "phone": gym.next_phone(), "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    assert r.status_code == 201 and "share" not in r.json()
    inv_id = r.json()["payment"]["invoice"]["id"]
    assert client.post(f"/billing/invoices/{inv_id}/share", headers=auth(gym.trainer)).status_code == 403


def test_invoice_link_for_one_gym_cannot_be_made_by_another(client, gym, platform_token):
    other = Gym(client, platform_token)
    m = gym.join()
    pay = client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"}).json()
    assert client.post(f"/billing/invoices/{pay['invoice']['id']}/share", headers=auth(other.owner)).status_code == 404


def test_invoice_pdf_survives_markup_in_names(client, gym):
    client.put("/gym/settings", headers=auth(gym.owner), json={"name": "Iron <b>Temple</i> & Co", "timezone": "Asia/Kolkata"})
    r = client.post("/members", headers=auth(gym.owner), json={
        "full_name": "Rahul <para>", "phone": gym.next_phone(), "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    pdf = client.get(f"/billing/invoices/{r.json()['payment']['invoice']['id']}.pdf", headers=auth(gym.owner))
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


# ---------------------------------------------------------------- support access

def test_impersonation_needs_a_reason_is_logged_and_cannot_change_the_owners_login(client, gym, platform_token, db):
    assert client.post(f"/platform/gyms/{gym.id}/impersonate", headers=auth(platform_token), json={"reason": ""}).status_code == 422
    r = client.post(f"/platform/gyms/{gym.id}/impersonate", headers=auth(platform_token), json={"reason": "Help with invoice setup"})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    me = client.get("/auth/me", headers=auth(token))
    assert me.status_code == 200 and me.json()["role"] == "admin"
    assert me.json()["support_session"] is True  # the app shows the "Back to Veltrix" banner from this
    assert client.get("/auth/me", headers=auth(gym.owner)).json()["support_session"] is False
    assert client.post("/auth/sign-out-everywhere", headers=auth(token)).status_code == 403
    assert db.execute(text("select count(*) from impersonations where tenant_id = :t"), {"t": gym.id}).scalar() == 1
    assert db.execute(text("select count(*) from security_events where tenant_id = :t and kind = 'support_access'"), {"t": gym.id}).scalar() == 1


# ---------------------------------------------------------------- two-factor for the Veltrix team

def test_totp_matches_the_rfc_6238_test_vector():
    seed = base64.b32encode(b"12345678901234567890").decode()
    assert totp.verify(seed, "287082", now=59) == 1
    assert totp.verify(seed, "287082", last_step=1, now=59) is None  # a used code is refused
    assert totp.verify(seed, "000000", now=59) is None and totp.verify(seed, "abc", now=59) is None


# ---------------------------------------------------------------- monitoring

def test_usage_counters_flush_to_the_gym_tracker(client, gym, platform_token):
    usage.record(gym.id, 200, 40)
    usage.record(gym.id, 200, 60)
    usage.record(gym.id, 500, 2500)
    assert usage.flush() >= 1
    r = client.get(f"/platform/gyms/{gym.id}/tracker", headers=auth(platform_token))
    assert r.status_code == 200, r.text
    assert r.json()["usage"]["requests"] >= 3


def test_repeated_failed_sign_ins_are_recorded_as_a_security_event(client, gym, platform_token, db):
    for _ in range(12):
        client.post("/auth/staff/login", json={"gym_code": gym.code, "email": f"owner@{gym.code}.in", "password": "wrong-pass-1"})
    assert db.execute(text("select count(*) from security_events where tenant_id = :t and kind = 'login_locked'"), {"t": gym.id}).scalar() >= 1
    assert client.get("/platform/monitoring", headers=auth(platform_token)).status_code == 200


# ---------------------------------------------------------------- plans: 30 days, change, plain words for 40+

PROFILE = {"age": 27, "sex": "female", "height_cm": 162, "weight_kg": 64, "goal": "build_muscle", "experience": "intermediate",
           "days_per_week": 4, "diet": "veg", "conditions": [], "pains": []}


def test_members_over_40_get_plain_language_plans_and_the_simple_screens(client, gym):
    m = gym.join()
    r = client.put("/coaching/profile", headers=auth(m["token"]), json={**PROFILE, "age": 58, "days_per_week": 3, "experience": "beginner"})
    assert r.status_code == 200, r.text
    assert client.get("/auth/me", headers=auth(m["token"])).json()["simple_ui"] is True
    young = gym.join()
    client.put("/coaching/profile", headers=auth(young["token"]), json=PROFILE)
    assert client.get("/auth/me", headers=auth(young["token"])).json()["simple_ui"] is False
    client.put("/auth/me/ui-mode", headers=auth(young["token"]), json={"ui_mode": "simple"})
    assert client.get("/auth/me", headers=auth(young["token"])).json()["simple_ui"] is True
    client.put("/auth/me/ui-mode", headers=auth(m["token"]), json={"ui_mode": "full"})
    assert client.get("/auth/me", headers=auth(m["token"])).json()["simple_ui"] is False
    assert client.put("/auth/me/ui-mode", headers=auth(m["token"]), json={"ui_mode": "weird"}).status_code == 422


# ---------------------------------------------------------------- plans refresh every 30 days

def test_plan_runs_30_days_then_is_replaced(client, gym, db):
    from app.common import today_for
    from app.services.coaching import run_plan_refresh

    m = gym.join()
    client.put("/coaching/profile", headers=auth(m["token"]), json=PROFILE)
    first = client.get("/coaching/plan", headers=auth(m["token"])).json()
    plan = first.get("plan") or first
    assert plan["days_left"] in (29, 30) and plan["refresh_state"] == "fresh"
    assert run_plan_refresh(db, today_for)["plans_refreshed"] == 0  # not due yet
    db.execute(text("update coaching_plans set refresh_due = current_date - 1 where user_id = :u and status = 'sent'"), {"u": m["id"]})
    db.commit()
    due = client.get("/coaching/plan", headers=auth(m["token"])).json()
    assert (due.get("plan") or due)["refresh_state"] == "due"
    assert run_plan_refresh(db, today_for)["plans_refreshed"] >= 1
    db.commit()
    nxt = client.get("/coaching/plan", headers=auth(m["token"])).json()
    nxt = nxt.get("plan") or nxt
    assert nxt["version"] == plan["version"] + 1 and nxt["days_left"] in (29, 30)


# ---------------------------------------------------------------- owner dashboard shows the activities

def test_owner_dashboard_breaks_out_activities(client, gym):
    m = gym.join()
    zumba = _plan(client, gym)
    for pid in (gym.plans["Annual"]["id"], zumba):
        client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": pid, "method": "cash"})
    d = client.get("/dashboard/overview", headers=auth(gym.owner)).json()
    assert any(a["key"] == "Zumba" and a["members"] == 1 for a in d["activity_mix"])
    assert d["revenue"][-1]["activity"] == 120000
    assert d["kpi"]["activity_members"] == 1
    t = client.get("/dashboard/overview", headers=auth(gym.trainer)).json()
    assert t["revenue"] == [] and t["kpi"]["revenue_month_paise"] is None  # trainers never see money


# ---------------------------------------------------------------- Veltrix team two-factor flow

def test_platform_two_factor_flow(client, db):
    import time as _t
    email = f"2fa-{uuid.uuid4().hex[:6]}@veltrix.test"
    pw = "another-pass-123"
    db.execute(text("insert into platform_admins (email, full_name, password_hash) values (:e, 'Two', :h)"),
               {"e": email, "h": hash_secret(pw)})
    db.commit()
    login = lambda **extra: client.post("/auth/platform/login", json={"email": email, "password": pw, **extra})
    token = login().json()["access_token"]
    setup = client.post("/auth/platform/2fa/setup", headers=auth(token))
    assert setup.status_code == 200 and setup.json()["otpauth_uri"].startswith("otpauth://totp/")
    seed = setup.json()["key"]
    assert login().status_code == 200  # not enforced until confirmed
    step_now = int(_t.time() // 30)
    bad = client.post("/auth/platform/2fa/enable", headers=auth(token), json={"password": pw, "code": "000000"})
    assert bad.status_code in (400, 401)
    ok = client.post("/auth/platform/2fa/enable", headers=auth(token), json={"password": pw, "code": totp._code(seed, step_now)})
    assert ok.status_code == 200, ok.text
    assert login().status_code == 428
    assert login(code="123456").status_code == 401
    assert login(code=totp._code(seed, step_now)).status_code == 401  # the enabling code can't be replayed
    assert login(code=totp._code(seed, step_now + 1)).status_code == 200
    assert client.get("/auth/platform/me", headers=auth(token)).json()["totp_enabled"] is True


# ---------------------------------------------------------------- every route needs sign-in; every table has RLS

PUBLIC = {
    ("GET", "/health"), ("GET", "/ready"),
    ("GET", "/auth/gym/{code}"), ("GET", "/auth/gym/{code}/manifest.webmanifest"), ("GET", "/auth/gym/{code}/logo"),
    ("POST", "/auth/staff/login"), ("POST", "/auth/member/login"), ("POST", "/auth/join"), ("POST", "/auth/platform/login"),
    ("GET", "/auth/gym/{code}/enquiry"), ("POST", "/auth/gym/{code}/enquiry"),  # the public enquiry form (leads module)
    ("POST", "/payments/webhook"), ("POST", "/jobs/daily"), ("POST", "/jobs/heartbeat"),
    ("GET", "/public/invoices/{token}.pdf"),
}


def test_every_route_refuses_anonymous_callers_except_the_public_list(client):
    from fastapi.routing import APIRoute

    leaks = []
    for route in client.app.routes:
        if not isinstance(route, APIRoute) or route.endpoint.__module__.startswith("tests"):
            continue  # routes other tests add to the app (e.g. a deliberate crash route) are not part of the product
        for method in route.methods - {"HEAD", "OPTIONS"}:
            if (method, route.path) in PUBLIC:
                continue
            path = route.path.replace("{", "").replace("}", "")  # path params become literal text
            r = client.request(method, path, json={} if method in ("POST", "PUT", "PATCH") else None)
            if r.status_code not in (401, 403, 404, 405):
                leaks.append((method, route.path, r.status_code))
    assert leaks == [], f"routes answer without a sign-in: {leaks}"


def test_every_table_has_row_level_security(db):
    rows = db.execute(text("""
        select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity""")).scalars().all()
    assert rows == []


# ---------------------------------------------------------------- password rules

@pytest.mark.parametrize("bad", ["short1", "allletters", "12345678", "password1", "aaaa1111", "x" * 73 + "1"])
def test_weak_passwords_are_refused(bad):
    from fastapi import HTTPException
    from app.services.people import validate_password
    with pytest.raises(HTTPException):
        validate_password(bad)


def test_a_reasonable_password_is_accepted():
    from app.services.people import validate_password
    validate_password("Gym2026rocks")


# ---------------------------------------------------------------- right to erasure

def test_erasing_a_member_removes_personal_data_but_keeps_financial_records(client, gym, db):
    m = gym.join(name="Asha")
    client.post("/billing/payments", headers=auth(gym.owner), json={
        "member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    # Needs an explicit confirmation, and only the owner can do it.
    assert client.post(f"/members/{m['id']}/erase", headers=auth(gym.owner), json={}).status_code == 422
    assert client.post(f"/members/{m['id']}/erase", headers=auth(m["token"]), json={"confirm": True}).status_code == 403
    r = client.post(f"/members/{m['id']}/erase", headers=auth(gym.owner), json={"confirm": True})
    assert r.status_code == 200, r.text
    u = db.execute(text("select full_name, email, phone_hash, phone_enc, phone_last4, active from users where id = :i"),
                   {"i": m["id"]}).mappings().first()
    assert u["full_name"] == "Former member" and u["phone_hash"] is None and u["phone_enc"] is None and u["phone_last4"] is None
    assert u["active"] is False and u["email"].endswith("@erased.invalid")
    # The old session and the old PIN no longer work.
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 401
    assert client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": m["pin"]}).status_code == 401
    # Payments and invoices are kept.
    assert db.execute(text("select count(*) from payments where user_id = :i"), {"i": m["id"]}).scalar() == 1
    assert db.execute(text("select count(*) from invoices where user_id = :i"), {"i": m["id"]}).scalar() == 1
    assert db.execute(text("select count(*) from audit_log where action = 'member.erased' and tenant_id = :t"), {"t": gym.id}).scalar() == 1
