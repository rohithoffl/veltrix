"""Levels and XP, personal records, monthly challenges, leaderboard privacy, TV, trainer scorecard."""
from datetime import date

from sqlalchemy import text

from app.services.levels import level_for

from .conftest import GYM_POS, auth


def test_levels():
    assert level_for(0)["name"] == "Rookie" and level_for(299)["name"] == "Rookie"
    assert level_for(300)["name"] == "Regular" and level_for(5000)["name"] == "Legend"
    assert level_for(5000)["next_at"] is None and level_for(1000)["next_at"] == 2500


def test_xp_from_visits_badges_and_renewals(client, gym):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)  # same day: no double XP
    lvl = client.get("/me/achievements", headers=auth(m["token"])).json()["level"]
    assert lvl["xp"] == 10 + 30  # a visit + the "first step" badge
    client.post("/billing/payments", headers=auth(gym.owner), json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": "cash"})
    assert client.get("/me/achievements", headers=auth(m["token"])).json()["level"]["xp"] == 90
    staff_view = client.get("/levels/members", headers=auth(gym.trainer)).json()
    assert staff_view[m["id"]]["xp"] == 90


def test_personal_records(client, gym):
    m = gym.join()
    r1 = client.post("/me/records", headers=auth(m["token"]), json={"exercise": "squat", "value": 60, "reps": 5}).json()
    assert r1["is_best"] is True and r1["previous_best"] is None
    assert client.post("/me/records", headers=auth(m["token"]), json={"exercise": "squat", "value": 55}).json()["is_best"] is False
    r3 = client.post(f"/members/{m['id']}/records", headers=auth(gym.trainer), json={"exercise": "squat", "value": 62.5}).json()
    assert r3["is_best"] is True and r3["previous_best"] == 60
    # For a run, lower is better.
    client.post("/me/records", headers=auth(m["token"]), json={"exercise": "run_5k", "value": 1800})
    assert client.post("/me/records", headers=auth(m["token"]), json={"exercise": "run_5k", "value": 1750}).json()["is_best"] is True
    recs = {r["exercise"]: r for r in client.get(f"/members/{m['id']}/records", headers=auth(gym.owner)).json()}
    assert recs["squat"]["best"]["value"] == 62.5 and len(recs["squat"]["history"]) == 3
    assert recs["run_5k"]["best"]["value"] == 1750
    assert client.post("/me/records", headers=auth(m["token"]), json={"exercise": "curl", "value": 10}).status_code == 422
    assert client.get("/me/achievements", headers=auth(m["token"])).json()["level"]["xp"] == 4 * 25
    other = gym.join(name="Other")
    rid = recs["squat"]["history"][0]["id"]
    assert client.delete(f"/records/{rid}", headers=auth(other["token"])).status_code == 404
    assert client.delete(f"/records/{rid}", headers=auth(m["token"])).status_code == 200


def test_challenge_completes_and_leaderboard_privacy(client, gym, db):
    today = date.today()
    r = client.post("/gym/challenges", headers=auth(gym.owner), json={
        "name": "1 visit this month", "kind": "visits", "target": 1, "starts_on": today.replace(day=1).isoformat(),
        "ends_on": today.isoformat(), "reward_text": "A free shake"})
    assert r.status_code == 201, r.text
    assert client.post("/gym/challenges", headers=auth(gym.trainer), json={}).status_code in (403, 422)
    a, b = gym.join(name="Asha Rao"), gym.join(name="Bilal Khan")
    for m in (a, b):
        client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    ch = client.get("/challenges/current", headers=auth(a["token"])).json()
    assert ch[0]["done"] is True and ch[0]["progress"] == 1 and ch[0]["completed"] == 2
    client.put("/me/preferences", headers=auth(b["token"]), json={"leaderboard": "hidden"})
    board = client.get("/leaderboard?metric=visits", headers=auth(a["token"])).json()
    assert [x["name"] for x in board["rows"]] == ["Asha"] and board["rows"][0]["me"] is True
    assert board["rows"][0]["member_code"] is None
    hidden = client.get("/leaderboard?metric=visits", headers=auth(b["token"])).json()
    assert hidden["me"] == {"hidden": True}
    staff = client.get("/leaderboard?metric=visits", headers=auth(gym.owner)).json()
    assert {x["name"] for x in staff["rows"]} == {"Asha Rao", "Bilal Khan"}
    tv = client.get("/tv", headers=auth(gym.trainer)).json()
    assert tv["today"] and [x["name"] for x in tv["board"]] == [] and tv["challenges"][0]["completed"] == 2
    assert client.get("/tv", headers=auth(a["token"])).status_code == 403


def test_trainer_scorecard(client, gym, db):
    m = gym.join()
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    client.post("/coaching/messages", headers=auth(m["token"]), json={"body": "Can I swap rice for roti?"})
    db.execute(text("update messages set created_at = now() - interval '30 minutes' where member_id = :u"), {"u": m["id"]})
    db.commit()
    client.post(f"/coach/clients/{m['id']}/messages", headers=auth(gym.trainer), json={"body": "Yes, 2 rotis."})
    client.post("/coaching/checkins", headers=auth(m["token"]), json={"weight_kg": 70, "workouts_done": 3})
    cid = db.execute(text("select id from checkins where user_id = :u"), {"u": m["id"]}).scalar()
    client.post(f"/coach/checkins/{cid}/reply", headers=auth(gym.trainer), json={"body": "Good week"})
    mine = client.get("/coach/scorecard", headers=auth(gym.trainer)).json()["staff"]
    assert len(mine) == 1
    s = mine[0]
    assert s["clients"] == 1 and s["messages_answered"] == 1 and 25 <= s["avg_reply_minutes"] <= 35
    assert s["checkins_answered"] == 1 and s["checkins_received"] == 1
    everyone = client.get("/coach/scorecard", headers=auth(gym.owner)).json()["staff"]
    assert {x["role"] for x in everyone} == {"admin", "trainer"}
