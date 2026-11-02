"""Staff onboard a client: details, fitness profile, measurements, photo and first membership."""
import base64

from .conftest import auth

PROFILE = {"age": 29, "sex": "female", "height_cm": 162, "weight_kg": 64, "goal": "lose_fat", "experience": "beginner",
           "days_per_week": 4, "diet": "veg", "conditions": [], "pains": ["knee"], "notes": "Old knee injury, 2023"}
JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 200).decode()


def test_trainer_onboards_client_with_everything(client, gym):
    phone = gym.next_phone()
    r = client.post("/members", headers=auth(gym.trainer), json={
        "full_name": "Neha Rao", "phone": phone, "joined_on": "2026-11-10",
        "plan_id": gym.plans["Quarterly"]["id"], "method": "upi",
        "profile": PROFILE, "measurement": {"weight_kg": 64, "height_cm": 162, "waist_cm": 78, "body_fat_pct": 28},
    })
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["pin"] and res["gym"]["code"] == gym.code
    assert res["payment"]["subscription"]["starts_on"] == "2026-11-10"
    assert res["payment"]["subscription"]["ends_on"] == "2027-02-09"
    assert res["plan"]["status"] in ("needs_review", "sent")
    mid = res["id"]
    assert client.put(f"/members/{mid}/photo", headers=auth(gym.trainer), json={"data_url": JPEG}).status_code == 200
    photo = client.get(f"/members/{mid}/photo", headers=auth(gym.owner))
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    d = client.get(f"/members/{mid}", headers=auth(gym.trainer)).json()
    assert d["has_photo"] is True and d["profile"]["notes"] == "Old knee injury, 2023"
    ms = client.get(f"/members/{mid}/measurements", headers=auth(gym.trainer)).json()
    assert ms[0]["waist_cm"] == 78.0
    assert client.post(f"/members/{mid}/measurements", headers=auth(gym.trainer), json={"waist_cm": 76}).status_code == 201
    assert client.post(f"/members/{mid}/measurements", headers=auth(gym.trainer), json={}).status_code == 422
    # The member signs in with the PIN and skips the questionnaire: it was filled in at the desk.
    login = client.post("/auth/member/login", json={"gym_code": gym.code, "phone": phone, "pin": res["pin"]})
    assert login.status_code == 200, login.text
    me = client.get("/auth/me", headers=auth(login.json()["access_token"])).json()
    assert me["has_profile"] is True


def test_photo_rules(client, gym):
    m = gym.join()
    bad = "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode()
    assert client.put(f"/members/{m['id']}/photo", headers=auth(gym.trainer), json={"data_url": bad}).status_code == 422
    fake = "data:image/jpeg;base64," + base64.b64encode(b"not a jpeg").decode()
    assert client.put(f"/members/{m['id']}/photo", headers=auth(gym.trainer), json={"data_url": fake}).status_code == 422
    assert client.put(f"/members/{m['id']}/photo", headers=auth(m["token"]), json={"data_url": JPEG}).status_code == 403
    client.put(f"/members/{m['id']}/photo", headers=auth(gym.owner), json={"data_url": JPEG})
    assert client.get(f"/members/{m['id']}/photo", headers=auth(m["token"])).status_code == 200
    other = gym.join(name="Other")
    assert client.get(f"/members/{m['id']}/photo", headers=auth(other["token"])).status_code == 404


def test_quote_with_start_date_and_manifest(client, gym):
    q = client.get(f"/gym/plans/{gym.plans['Monthly']['id']}/quote?starts_on=2026-01-31", headers=auth(gym.trainer)).json()
    assert q["ends_on"] == "2026-02-27"
    man = client.get(f"/auth/gym/{gym.code}/manifest.webmanifest")
    assert man.status_code == 200 and man.headers["content-type"].startswith("application/manifest+json")
    body = man.json()
    assert body["name"] == "Iron Temple" and body["start_url"].endswith(f"/g/{gym.code}?source=app")
