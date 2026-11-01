"""WhatsApp welcome and renewal reminders, with Meta's API replaced by a fake."""
import dataclasses
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from .conftest import auth


class FakeMeta:
    def __init__(self):
        self.sent = []
        self.fail_with = None

    def post(self, url, headers=None, json=None, timeout=None):
        self.sent.append({"url": url, "to": json["to"], "template": json["template"]["name"],
                          "params": [p["text"] for p in json["template"]["components"][0]["parameters"]],
                          "token": headers["Authorization"]})
        return _Resp(self.fail_with)


class _Resp:
    def __init__(self, fail):
        self.fail = fail
        self.ok = fail is None
        self.status_code = 200 if self.ok else 400

    def json(self):
        if self.ok:
            return {"messages": [{"id": "wamid.TEST"}]}
        return {"error": {"code": self.fail, "message": "nope", "error_data": {"details": "Recipient not in allowed list"}}}


@pytest.fixture()
def meta(monkeypatch):
    from app.routers import notifications
    from app.services import whatsapp

    fake = FakeMeta()
    s = dataclasses.replace(whatsapp.settings, whatsapp_phone_number_id="111222", whatsapp_token="shared-token",
                            jobs_secret="job-secret", public_app_url="https://app.test")
    monkeypatch.setattr(whatsapp, "settings", s)
    monkeypatch.setattr(notifications, "settings", s)
    monkeypatch.setattr(whatsapp.requests, "post", fake.post)
    return fake


def test_welcome_on_join(client, gym, meta):
    m = gym.join(name="Priya Iyer")
    assert len(meta.sent) == 1
    msg = meta.sent[0]
    assert msg["to"] == f"91{m['phone']}" and msg["template"] == "veltrix_welcome"
    assert msg["params"] == ["Priya", "Iron Temple", m["code"], f"https://app.test/g/{gym.code}"]
    assert "/111222/messages" in msg["url"]
    log = client.get("/gym/whatsapp/log", headers=auth(gym.owner)).json()
    assert log[0]["status"] == "sent" and log[0]["kind"] == "welcome"


def test_welcome_on_front_desk_signup_and_opt_out(client, gym, meta):
    client.post("/members", headers=auth(gym.owner), json={"full_name": "Rahul", "phone": gym.next_phone(), "whatsapp_opt_in": True})
    client.post("/members", headers=auth(gym.owner), json={"full_name": "Not Asked", "phone": gym.next_phone()})
    gym.join(name="Declined", whatsapp=False)
    assert [x["params"][0] for x in meta.sent] == ["Rahul"]


def test_member_can_turn_off_whatsapp(client, gym, meta, db):
    m = gym.join()
    client.put("/auth/me/whatsapp", headers=auth(m["token"]), json={"opt_in": False})
    assert client.get("/auth/me", headers=auth(m["token"])).json()["whatsapp_opt_in"] is False
    _expiring(client, gym, m, 3)
    client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"})
    assert to(meta, m) == []


def _expiring(client, gym, m, days_left):
    """Give the member a monthly plan that ends in `days_left` days."""
    from app.services.offers import add_months

    target = date.today() + timedelta(days=days_left)
    start = add_months(target + timedelta(days=1), -1)
    r = client.post("/billing/payments", headers=auth(gym.owner), json={
        "member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash", "starts_on": start.isoformat()})
    end = date.fromisoformat(r.json()["subscription"]["ends_on"])
    assert abs((end - target).days) <= 1  # month-end clamping can move it by a day
    return end


def to(meta, m, template="veltrix_renewal"):
    """Messages sent to this member (other tests' gyms share the database)."""
    return [x for x in meta.sent if x["to"] == f"91{m['phone']}" and x["template"] == template]


def test_renewal_reminders_once_per_end_date(client, gym, meta):
    soon, later, renewed = gym.join(name="Soon"), gym.join(name="Later"), gym.join(name="Renewed")
    end = _expiring(client, gym, soon, 5)
    _expiring(client, gym, later, 20)
    _expiring(client, gym, renewed, 2)
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": renewed["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    meta.sent.clear()
    assert client.post("/jobs/daily").status_code == 403
    assert client.post("/jobs/daily", headers={"X-Job-Secret": "wrong"}).status_code == 403
    r = client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"}).json()
    assert [x["params"] for x in to(meta, soon)] == [["Soon", "Iron Temple", end.strftime("%d %b %Y")]]
    assert to(meta, later) == [] and to(meta, renewed) == []
    assert r["sent"] >= 1
    client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"})
    assert len(to(meta, soon)) == 1  # no repeat


def test_owner_settings_toggle_and_reminder_window(client, gym, meta):
    m = gym.join()
    _expiring(client, gym, m, 10)
    client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"})
    assert to(meta, m) == []  # 10 days out, default window is 7
    client.put("/gym/whatsapp", headers=auth(gym.owner), json={"wa_welcome": True, "wa_renewal": True, "wa_renewal_days": 14})
    client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"})
    assert len(to(meta, m)) == 1
    client.put("/gym/whatsapp", headers=auth(gym.owner), json={"wa_welcome": False, "wa_renewal": True, "wa_renewal_days": 7})
    n = gym.join()
    assert to(meta, n, "veltrix_welcome") == []


def test_gym_own_number_is_used_and_token_encrypted(client, gym, meta, db):
    client.put("/gym/whatsapp", headers=auth(gym.owner), json={
        "wa_welcome": True, "wa_renewal": True, "wa_renewal_days": 7, "wa_phone_number_id": "999888", "wa_token": "gym-own-token"})
    stored = db.execute(text("select wa_token_enc from tenants where id = :t"), {"t": gym.id}).scalar()
    assert stored and "gym-own-token" not in stored
    status = client.get("/gym/whatsapp", headers=auth(gym.owner)).json()
    assert status["source"] == "own" and "wa_token" not in status
    gym.join()
    assert "/999888/messages" in meta.sent[-1]["url"] and meta.sent[-1]["token"] == "Bearer gym-own-token"


def test_free_gyms_get_no_automatic_messages(client, gym, meta, platform_token):
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"tier": "free"})
    gym.join()
    assert meta.sent == []
    assert client.post("/gym/whatsapp/test", headers=auth(gym.owner), json={"phone": gym.next_phone()}).status_code == 402


def test_test_message_explains_meta_errors(client, gym, meta):
    meta.fail_with = 131030
    r = client.post("/gym/whatsapp/test", headers=auth(gym.owner), json={"phone": gym.next_phone()})
    assert r.status_code == 502 and "allowed list" in r.json()["detail"]
    meta.fail_with = None
    assert client.post("/gym/whatsapp/test", headers=auth(gym.owner), json={"phone": gym.next_phone()}).json()["sent_from"] == "shared"


def test_whatsapp_failure_never_breaks_signup(client, gym, meta):
    meta.fail_with = 190
    m = gym.join()
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 200
    assert client.get("/gym/whatsapp/log", headers=auth(gym.owner)).json()[0]["status"] == "failed"


# ---------------------------------------------------------------- Twilio (no Facebook needed)

class FakeTwilio:
    def __init__(self):
        self.sent = []
        self.fail_with = None

    def post(self, url, auth=None, data=None, timeout=None):
        self.sent.append({"url": url, "auth": auth, **data})
        return _TwResp(self.fail_with)


class _TwResp:
    def __init__(self, fail):
        self.ok = fail is None
        self.status_code = 201 if self.ok else 400
        self.fail = fail

    def json(self):
        return {"sid": "SM123"} if self.ok else {"code": self.fail, "message": "Twilio says no"}


@pytest.fixture()
def twilio(monkeypatch):
    from app.routers import notifications
    from app.services import whatsapp

    fake = FakeTwilio()
    s = dataclasses.replace(whatsapp.settings, whatsapp_phone_number_id="", whatsapp_token="",
                            twilio_account_sid="AC1", twilio_auth_token="tw-secret", twilio_whatsapp_from="whatsapp:+14155238886",
                            twilio_content_sid_welcome="", twilio_content_sid_renewal="", twilio_sandbox_join="join bright-tiger",
                            jobs_secret="job-secret", public_app_url="https://app.test")
    monkeypatch.setattr(whatsapp, "settings", s)
    monkeypatch.setattr(notifications, "settings", s)
    monkeypatch.setattr(whatsapp.requests, "post", fake.post)
    return fake


def test_twilio_sandbox_sends_plain_text_welcome(client, gym, twilio):
    m = gym.join(name="Priya Iyer")
    msg = [x for x in twilio.sent if x["To"] == f"whatsapp:+91{m['phone']}"][0]
    assert msg["From"] == "whatsapp:+14155238886" and msg["auth"] == ("AC1", "tw-secret")
    assert msg["Body"].startswith("Hi Priya, your membership account at Iron Temple is ready. Your member ID is " + m["code"])
    assert "/Accounts/AC1/Messages.json" in msg["url"]
    status = client.get("/gym/whatsapp", headers=auth(gym.owner)).json()
    assert status["provider"] == "twilio" and status["sandbox"] is True and status["sandbox_join"] == "join bright-tiger"


def test_twilio_uses_approved_templates_when_configured(client, gym, twilio, monkeypatch):
    from app.services import whatsapp

    monkeypatch.setattr(whatsapp, "settings", dataclasses.replace(whatsapp.settings, twilio_content_sid_renewal="HXrenew"))
    m = gym.join()
    end = _expiring(client, gym, m, 4)
    client.post("/jobs/daily", headers={"X-Job-Secret": "job-secret"})
    msg = [x for x in twilio.sent if x["To"] == f"whatsapp:+91{m['phone']}" and x.get("ContentSid") == "HXrenew"][0]
    assert "Body" not in msg
    import json

    assert json.loads(msg["ContentVariables"]) == {"1": "Priya", "2": "Iron Temple", "3": end.strftime("%d %b %Y")}


def test_twilio_sandbox_error_is_explained(client, gym, twilio):
    twilio.fail_with = 63015
    r = client.post("/gym/whatsapp/test", headers=auth(gym.owner), json={"phone": gym.next_phone()})
    assert r.status_code == 502 and "hasn't joined the Twilio Sandbox" in r.json()["detail"]


def test_meta_wins_over_twilio_when_both_set(client, gym, twilio, monkeypatch):
    from app.services import whatsapp

    monkeypatch.setattr(whatsapp, "settings", dataclasses.replace(whatsapp.settings, whatsapp_phone_number_id="111", whatsapp_token="t"))
    meta_calls = []
    monkeypatch.setattr(whatsapp, "send_template", lambda *a: (meta_calls.append(a), (True, "wamid", "sent"))[1])
    gym.join()
    assert meta_calls and not twilio.sent
