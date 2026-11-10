"""
Tests run against a real PostgreSQL database (TEST_DATABASE_URL), recreated for each test session.
Example: TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/veltrix_test pytest
"""
import os
import time
import uuid

import psycopg
import pytest

# Gyms run on IST; make the test process agree, so date.today() matches the gym's "today".
os.environ["TZ"] = "Asia/Kolkata"
time.tzset()

ADMIN_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@localhost:5432/veltrix_test")
os.environ["DATABASE_URL"] = ADMIN_URL
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("FRONTEND_ORIGINS", "http://localhost:5173")
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ["USAGE_FLUSH_SECONDS"] = "0"  # tests flush usage counters by hand


def _recreate_database(url: str) -> None:
    info = psycopg.conninfo.conninfo_to_dict(url)
    dbname = info.pop("dbname")
    with psycopg.connect(psycopg.conninfo.make_conninfo(**info, dbname="postgres"), autocommit=True) as conn:
        conn.execute(f'drop database if exists "{dbname}" with (force)')
        conn.execute(f'create database "{dbname}"')


_recreate_database(ADMIN_URL)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, run_migrations  # noqa: E402
from app.main import app  # noqa: E402
from app.security import hash_secret  # noqa: E402

run_migrations()

GYM_POS = {"latitude": 12.9716, "longitude": 77.5946}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db():
    s = SessionLocal()
    yield s
    s.close()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def platform_token(client):
    with SessionLocal() as s:
        s.execute(text("""insert into platform_admins (email, full_name, password_hash)
                          values ('ops@veltrix.test', 'Ops', :h) on conflict do nothing"""),
                  {"h": hash_secret("platform-pass-123")})
        s.commit()
    r = client.post("/auth/platform/login", json={"email": "ops@veltrix.test", "password": "platform-pass-123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


class Gym:
    """A freshly onboarded gym with an owner, a trainer and helpers to add members."""

    def __init__(self, client, platform_token, tier="pro"):
        self.client = client
        self.code = f"gym-{uuid.uuid4().hex[:8]}"
        r = client.post("/platform/gyms", headers=auth(platform_token), json={
            "code": self.code, "name": "Iron Temple", "owner_name": "Owner", "owner_email": f"owner@{self.code}.in",
            "owner_password": "owner-pass-1", "tier": tier,
        })
        assert r.status_code == 201, r.text
        self.id = r.json()["id"]
        self.owner = self.staff_login(f"owner@{self.code}.in", "owner-pass-1")
        r = client.put("/gym/location", headers=auth(self.owner), json={"name": "Main", **GYM_POS, "radius_m": 60})
        assert r.status_code == 200, r.text
        r = client.post("/staff", headers=auth(self.owner), json={
            "full_name": "Tara Trainer", "email": f"trainer@{self.code}.in", "password": "trainer-pass-1", "role": "trainer"})
        assert r.status_code == 201, r.text
        self.trainer_id = r.json()["id"]
        self.trainer = self.staff_login(f"trainer@{self.code}.in", "trainer-pass-1")
        self.plans = {p["name"]: p for p in client.get("/gym/plans", headers=auth(self.owner)).json()}
        self._phone = 9000000000 + int(uuid.uuid4().int % 90000000)

    def staff_login(self, email, password):
        r = self.client.post("/auth/staff/login", json={"gym_code": self.code, "email": email, "password": password})
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    def next_phone(self) -> str:
        self._phone += 1
        return str(self._phone)

    def join(self, name="Priya", pin="2580", whatsapp=True):
        phone = self.next_phone()
        r = self.client.post("/auth/join", json={"gym_code": self.code, "first_name": name, "phone": phone,
                                                 "pin": pin, "pin_again": pin, "consent": True,
                                                 "whatsapp_opt_in": whatsapp})
        assert r.status_code == 201, r.text
        token = r.json()["access_token"]
        me = self.client.get("/auth/me", headers=auth(token)).json()
        return {"token": token, "id": me["id"], "phone": phone, "pin": pin, "code": me["member_code"]}


@pytest.fixture()
def gym(client, platform_token):
    return Gym(client, platform_token)


@pytest.fixture(autouse=True)
def _clear_throttle():
    """Every request in tests comes from one IP; reset the failure counters between tests."""
    with SessionLocal() as s:
        s.execute(text("delete from login_attempts"))
        s.commit()
