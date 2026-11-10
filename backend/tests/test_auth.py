from sqlalchemy import text

from .conftest import auth


def test_health_and_ready(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/ready").json()["status"] == "ready"


def test_rls_enabled_on_every_table(db):
    off = db.execute(text("select tablename from pg_tables where schemaname = 'public' and not rowsecurity")).scalars().all()
    # schema_migrations is created before the RLS migration runs; everything else must be locked down.
    assert set(off) <= {"schema_migrations"}


def test_gym_lookup_by_code(client, gym):
    r = client.get(f"/auth/gym/{gym.code}")
    assert r.json() == {"code": gym.code, "name": "Iron Temple", "theme": {"key": "veltrix", "a": None, "b": None},
                        "logo_v": None}
    assert client.get("/auth/gym/no-such-gym").status_code == 404


def test_member_join_and_login_with_phone_and_pin(client, gym):
    m = gym.join()
    assert m["code"].startswith("C")
    r = client.post("/auth/member/login", json={"gym_code": gym.code, "phone": f"+91 {m['phone'][:5]} {m['phone'][5:]}", "pin": m["pin"]})
    assert r.status_code == 200 and r.json()["role"] == "member"
    bad = client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": "9999"})
    assert bad.status_code == 401 and bad.json()["detail"] == "Those details don't match our records"


def test_phone_is_not_stored_in_plain_text(gym, db):
    m = gym.join()
    row = db.execute(text("select phone_hash, phone_enc, phone_last4 from users where id = :u"), {"u": m["id"]}).mappings().first()
    assert m["phone"] not in (row["phone_hash"] or "") and m["phone"] not in (row["phone_enc"] or "")
    assert row["phone_last4"] == m["phone"][-4:]


def test_join_rejects_weak_or_mismatched_pins(client, gym):
    base = {"gym_code": gym.code, "first_name": "A", "phone": gym.next_phone(), "consent": True}
    assert client.post("/auth/join", json={**base, "pin": "1111", "pin_again": "1111"}).status_code == 422
    assert client.post("/auth/join", json={**base, "pin": "1234", "pin_again": "1234"}).status_code == 422
    assert client.post("/auth/join", json={**base, "pin": "2580", "pin_again": "2581"}).status_code == 422
    assert client.post("/auth/join", json={**base, "pin": "2580", "pin_again": "2580", "consent": False}).status_code == 422


def test_duplicate_phone_rejected(client, gym):
    m = gym.join()
    r = client.post("/auth/join", json={"gym_code": gym.code, "first_name": "B", "phone": m["phone"], "pin": "4826", "pin_again": "4826", "consent": True})
    assert r.status_code == 409


def test_login_is_throttled_after_repeated_failures(client, gym):
    m = gym.join()
    codes = [client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": "0000"}).status_code
             for _ in range(7)]
    assert codes[:5] == [401] * 5 and codes[5:] == [429, 429]
    # Even the right PIN is refused while locked.
    r = client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": m["pin"]})
    assert r.status_code == 429


def test_deactivated_member_token_stops_working(client, gym):
    m = gym.join()
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 200
    client.patch(f"/members/{m['id']}", headers=auth(gym.owner), json={"active": False})
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 401


def test_pin_reset_signs_member_out(client, gym):
    m = gym.join()
    r = client.post(f"/members/{m['id']}/reset-pin", headers=auth(gym.owner))
    new_pin = r.json()["pin"]
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 401
    ok = client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": new_pin})
    assert ok.status_code == 200


def test_change_secret_issues_new_token_and_revokes_old(client, gym):
    m = gym.join()
    r = client.post("/auth/change-secret", headers=auth(m["token"]), json={"current": m["pin"], "new": "7391"})
    assert r.status_code == 200
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 401
    assert client.get("/auth/me", headers=auth(r.json()["access_token"])).status_code == 200


def test_paused_gym_blocks_access(client, gym, platform_token):
    m = gym.join()
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"active": False})
    assert client.get("/auth/me", headers=auth(m["token"])).status_code == 403
    assert client.post("/auth/member/login", json={"gym_code": gym.code, "phone": m["phone"], "pin": m["pin"]}).status_code == 401
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"active": True})


def test_roles_are_enforced(client, gym):
    m = gym.join()
    assert client.get("/members", headers=auth(m["token"])).status_code == 403
    assert client.get("/dashboard/overview", headers=auth(m["token"])).status_code == 403
    # Trainers see members and the dashboard (see test_trainers.py) but not money or account controls.
    assert client.post("/billing/payments", headers=auth(gym.trainer), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"}).status_code == 403
    assert client.get("/billing/payments", headers=auth(gym.trainer)).status_code == 403
    assert client.post(f"/members/{m['id']}/reset-pin", headers=auth(gym.trainer)).status_code == 403
    assert client.patch(f"/members/{m['id']}", headers=auth(gym.trainer), json={"active": False}).status_code == 403
    assert client.get("/coach/today", headers=auth(m["token"])).status_code == 403
    assert client.get("/platform/gyms", headers=auth(gym.owner)).status_code == 403


def test_gyms_cannot_see_each_other(client, gym, platform_token):
    from .conftest import Gym

    other = Gym(client, platform_token)
    m = gym.join()
    assert client.get(f"/members/{m['id']}", headers=auth(other.owner)).status_code == 404
    names = [x["full_name"] for x in client.get("/members", headers=auth(other.owner)).json()["items"]]
    assert "Priya" not in names
    # Staff of one gym can't sign in to another gym with the same credentials.
    r = client.post("/auth/staff/login", json={"gym_code": other.code, "email": f"owner@{gym.code}.in", "password": "owner-pass-1"})
    assert r.status_code == 401


def test_validation_errors_are_readable(client):
    r = client.post("/auth/member/login", json={"gym_code": "x"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_server_errors_keep_cors_headers_and_hide_details():
    """A crash must reach the browser as a readable 500, not a misleading CORS error."""
    from fastapi.testclient import TestClient

    from app.main import app

    @app.get("/__boom")
    def boom():
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/__boom", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 500
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "secret" not in r.text and "Reference:" in r.json()["detail"]


def test_platform_admin_bootstrap_from_env(monkeypatch, client, db):
    from app.main import bootstrap_platform_admin

    monkeypatch.setenv("PLATFORM_ADMIN_EMAIL", "Boot@Veltrix.test")
    monkeypatch.setenv("PLATFORM_ADMIN_PASSWORD", "first-password-123")
    bootstrap_platform_admin()
    assert client.post("/auth/platform/login", json={"email": "boot@veltrix.test", "password": "first-password-123"}).status_code == 200
    # Running again with a different password never overwrites the existing account.
    monkeypatch.setenv("PLATFORM_ADMIN_PASSWORD", "attacker-password-999")
    bootstrap_platform_admin()
    assert client.post("/auth/platform/login", json={"email": "boot@veltrix.test", "password": "attacker-password-999"}).status_code == 401
