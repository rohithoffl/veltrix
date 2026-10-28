import json
from datetime import date, timedelta

import pytest

from app import plan_engine
from app.config import settings
from app.plan_engine import gemini

from .conftest import Gym, auth
from .test_coaching import PROFILE


@pytest.fixture()
def free_gym(client, platform_token):
    return Gym(client, platform_token, tier="free")


def test_me_reports_tier_and_features(client, gym, free_gym):
    pro = gym.join()
    free = free_gym.join()
    assert client.get("/auth/me", headers=auth(pro["token"])).json()["tier"] == "pro"
    me = client.get("/auth/me", headers=auth(free["token"])).json()
    assert me["tier"] == "free" and "coaching" not in me["features"] and "basic_plans" in me["features"]


def test_free_gym_gets_basic_plan_sent_even_with_flags(client, free_gym):
    m = free_gym.join()
    r = client.put("/coaching/profile", headers=auth(m["token"]), json={**PROFILE, "pains": ["knee"], "days_per_week": 6})
    assert r.json()["status"] == "sent"
    plan = client.get("/coaching/plan", headers=auth(m["token"])).json()["plan"]
    data = plan["data"]
    assert data["basic"] is True and data["meals"] is None and data["targets"] is None
    assert len(data["training"]["days"]) == 4  # basic tops out at 4 days
    names = [e["name"] for d in data["training"]["days"] for e in d["exercises"]]
    assert "Leg Extension" not in names and "Goblet Squat" not in names  # knee-loading moves left out
    assert "Talk to a trainer" in data["training"]["note"]


def test_pro_features_are_blocked_on_free(client, free_gym):
    m = free_gym.join()
    client.put("/coaching/profile", headers=auth(m["token"]), json=PROFILE)
    for path in ("/coaching/plan.pdf", "/coaching/checkins", "/coaching/messages", "/coaching/contest"):
        r = client.get(path, headers=auth(m["token"]))
        assert r.status_code == 402, path
        assert "Veltrix Pro" in r.json()["detail"]
    assert client.get("/coach/today", headers=auth(free_gym.owner)).status_code == 402
    assert client.get("/dashboard/drill/expiring", headers=auth(free_gym.owner)).status_code == 402
    # Core tools still work on Free.
    assert client.get("/dashboard/overview", headers=auth(free_gym.owner)).status_code == 200
    assert client.get("/coach/clients", headers=auth(free_gym.owner)).status_code == 200
    assert client.get("/members", headers=auth(free_gym.owner)).status_code == 200


def test_pro_trial_expires_back_to_free(client, gym, platform_token):
    m = gym.join()
    yesterday = (date.today() - timedelta(days=2)).isoformat()
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"pro_until": yesterday})
    assert client.get("/auth/me", headers=auth(m["token"])).json()["tier"] == "free"
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"clear_pro_until": True})
    assert client.get("/auth/me", headers=auth(m["token"])).json()["tier"] == "pro"


def test_platform_can_downgrade_and_list_tiers(client, gym, platform_token):
    client.patch(f"/platform/gyms/{gym.id}", headers=auth(platform_token), json={"tier": "free"})
    row = next(g for g in client.get("/platform/gyms", headers=auth(platform_token)).json() if g["id"] == gym.id)
    assert row["tier"] == "free"


# ---------------------------------------------------------------- Gemini engine (Google's API simulated)

P = {**PROFILE, "diet": "veg"}


class FakeResp:
    def __init__(self, payload, status=200):
        self.status_code = status
        self._payload = payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._payload


def _ai_answer(days=3, meal_items=("2 roti", "1 katori dal", "100 g paneer"), kcal_each=None):
    from app.plan_engine import rules

    t = rules.targets(P)
    each = kcal_each or t["calories"] // 4
    plan = {
        "training": {"split_name": "full body", "note": "Go steady.", "days": [
            {"title": f"Day {i + 1}: Full body", "exercises": [
                {"name": n, "muscle": "x", "equipment": "machine", "sets": 3, "reps": "10 to 12"}
                for n in ("Leg Press", "Lat Pulldown", "Chest Press", "Seated Row", "Plank")]}
            for i in range(days)]},
        "meals": [{"name": f"Meal {i}", "items": [{"amount": a.split(" ", 1)[0], "name": a.split(" ", 1)[1]} for a in meal_items],
                   "kcal": each, "protein_g": t["protein_g"] // 4 + 2} for i in range(4)],
        "meal_note": "Drink water.",
    }
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(plan)}]}}]}


@pytest.fixture()
def with_key():
    # Settings is a frozen dataclass; tests bypass that to switch the key on and back off.
    object.__setattr__(settings, "gemini_api_key", "test-key")
    yield
    object.__setattr__(settings, "gemini_api_key", "")


def test_gemini_plan_used_when_valid(monkeypatch, with_key):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent["prompt"] = json["contents"][0]["parts"][0]["text"]
        sent["headers"] = headers
        return FakeResp(_ai_answer())

    monkeypatch.setattr(gemini.requests, "post", fake_post)
    plan, flags, engine = plan_engine.generate(P, "pro")
    assert engine.startswith("gemini:") and plan["ai"] is True
    assert plan["meals"]["meals"][0]["items"][0]["name"] == "roti"
    assert plan["targets"]["calories"] > 1200  # numbers still from the rules engine
    assert "Priya" not in sent["prompt"] and sent["headers"]["x-goog-api-key"] == "test-key"


@pytest.mark.parametrize("answer, why", [
    (lambda: _ai_answer(days=2), "wrong number of days"),
    (lambda: _ai_answer(meal_items=("150 g chicken", "1 roti")), "meat for a vegetarian"),
    (lambda: _ai_answer(kcal_each=150), "calories far off target"),
    (lambda: {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}, "not JSON"),
    (lambda: {"error": "nope"}, "unexpected shape"),
])
def test_gemini_bad_answers_fall_back_to_rules(monkeypatch, with_key, answer, why):
    monkeypatch.setattr(gemini.requests, "post", lambda *a, **k: FakeResp(answer()))
    plan, flags, engine = plan_engine.generate(P, "pro")
    assert engine == "rules-v1", why


def test_gemini_rate_limit_and_outage_fall_back(monkeypatch, with_key):
    import requests

    monkeypatch.setattr(gemini.requests, "post", lambda *a, **k: FakeResp({}, status=429))
    assert plan_engine.generate(P, "pro")[2] == "rules-v1"

    def boom(*a, **k):
        raise requests.Timeout("slow")

    monkeypatch.setattr(gemini.requests, "post", boom)
    assert plan_engine.generate(P, "pro")[2] == "rules-v1"


def test_no_key_means_rules(monkeypatch):
    called = []
    monkeypatch.setattr(gemini.requests, "post", lambda *a, **k: called.append(1))
    assert plan_engine.generate(P, "pro")[2] == "rules-v1" and not called


def test_free_tier_never_calls_gemini(monkeypatch, with_key):
    called = []
    monkeypatch.setattr(gemini.requests, "post", lambda *a, **k: called.append(1))
    assert plan_engine.generate(P, "free")[2] == "basic-v1" and not called


def test_gemini_skips_a_retired_model(monkeypatch, with_key):
    import dataclasses

    calls = []

    def fake_post(url, **kw):
        calls.append(url)
        return FakeResp({}, status=404) if "old-model" in url else FakeResp(_ai_answer())

    monkeypatch.setattr(gemini, "settings", dataclasses.replace(gemini.settings, gemini_model="old-model, gemini-new"))
    monkeypatch.setattr(gemini.requests, "post", fake_post)
    plan, flags, engine = plan_engine.generate(P, "pro")
    assert engine == "gemini:gemini-new" and len(calls) == 2
