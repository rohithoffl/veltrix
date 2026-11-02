from .conftest import auth

PROFILE = {"age": 27, "sex": "female", "height_cm": 162, "weight_kg": 64, "goal": "lose_fat", "experience": "beginner",
           "days_per_week": 3, "diet": "veg", "conditions": [], "pains": []}


def test_autopilot_sends_plan_without_flags(client, gym):
    m = gym.join()
    r = client.put("/coaching/profile", headers=auth(m["token"]), json=PROFILE)
    assert r.status_code == 200 and r.json()["status"] == "sent"
    plan = client.get("/coaching/plan", headers=auth(m["token"])).json()["plan"]
    assert plan["data"]["targets"]["calories"] > 1200
    assert len(plan["data"]["training"]["days"]) == 3
    msgs = client.get("/coaching/messages", headers=auth(m["token"])).json()["messages"]
    assert "plan is ready" in msgs[-1]["body"]
    pdf = client.get("/coaching/plan.pdf", headers=auth(m["token"]))
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


def test_pain_sends_plan_to_coach_for_review(client, gym):
    m = gym.join()
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    r = client.put("/coaching/profile", headers=auth(m["token"]), json={**PROFILE, "pains": ["knee"], "conditions": ["high_bp"]})
    assert r.json()["status"] == "needs_review" and "Pain: Knee" in r.json()["flags"]
    assert client.get("/coaching/plan", headers=auth(m["token"])).json() == {"plan": None, "pending_review": True}

    today = client.get("/coach/today", headers=auth(gym.trainer)).json()
    assert today["kpi"]["needs_review"] == 1
    draft = today["needs_review"][0]

    record = client.get(f"/coach/clients/{m['id']}", headers=auth(gym.trainer)).json()
    plan = record["plans"][0]["data"]
    plan["training"]["days"][0]["exercises"][0]["sets"] = 5
    edited = client.post(f"/coach/clients/{m['id']}/plans", headers=auth(gym.trainer), json={
        "targets": plan["targets"], "training": plan["training"], "coach_notes": "Go easy on the knee for 2 weeks."})
    assert edited.status_code == 201
    # The earlier draft is replaced, so only one draft remains.
    assert client.post(f"/coach/plans/{draft['id']}/send", headers=auth(gym.trainer)).status_code == 409
    assert client.post(f"/coach/plans/{edited.json()['id']}/send", headers=auth(gym.trainer)).status_code == 200
    mine = client.get("/coaching/plan", headers=auth(m["token"])).json()["plan"]
    assert mine["data"]["coach_notes"].startswith("Go easy") and mine["data"]["training"]["days"][0]["exercises"][0]["sets"] == 5


def test_trainer_can_coach_any_member_and_filter_to_their_own(client, gym, platform_token):
    from .conftest import Gym
    m = gym.join()
    assert client.get(f"/coach/clients/{m['id']}", headers=auth(gym.trainer)).status_code == 200
    assert client.get("/coach/clients", headers=auth(gym.trainer)).json() == []
    assert len(client.get("/coach/clients?scope=gym", headers=auth(gym.trainer)).json()) == 1
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    assert [c["id"] for c in client.get("/coach/clients", headers=auth(gym.trainer)).json()] == [m["id"]]
    assert client.get("/coach/today?scope=mine", headers=auth(gym.trainer)).json()["kpi"]["clients"] == 1
    other_gym = Gym(client, platform_token)
    assert client.get(f"/coach/clients/{m['id']}", headers=auth(other_gym.trainer)).status_code == 404


def test_checkin_reply_and_messages(client, gym):
    m = gym.join()
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    assert client.post("/coaching/checkins", headers=auth(m["token"]), json={"weight_kg": 63.4, "workouts_done": 3, "note": "Felt good"}).status_code == 200
    client.post("/coaching/messages", headers=auth(m["token"]), json={"body": "Can I swap rice for roti at lunch?"})
    today = client.get("/coach/today", headers=auth(gym.trainer)).json()
    assert today["kpi"]["checkins_to_answer"] == 1 and today["kpi"]["unread_messages"] == 1
    cid = today["checkins"][0]["id"]
    client.post(f"/coach/checkins/{cid}/reply", headers=auth(gym.trainer), json={"body": "Great week, keep it up."})
    client.post(f"/coach/clients/{m['id']}/messages", headers=auth(gym.trainer), json={"body": "Yes, 2 rotis for 1 cup rice."})
    today = client.get("/coach/today", headers=auth(gym.trainer)).json()
    assert today["kpi"]["checkins_to_answer"] == 0 and today["kpi"]["unread_messages"] == 0
    summary = client.get("/coaching/summary", headers=auth(m["token"])).json()
    assert summary["unread"] == 2 and summary["checked_in_this_week"] is True
    client.get("/coaching/messages", headers=auth(m["token"]))
    assert client.get("/coaching/summary", headers=auth(m["token"])).json()["unread"] == 0


def test_contest_prep_timeline(client, gym):
    from datetime import date, timedelta

    m = gym.join()
    show = (date.today() + timedelta(weeks=15)).isoformat()
    r = client.put(f"/coach/clients/{m['id']}/contest", headers=auth(gym.owner), json={
        "division": "Men's Physique", "show_date": show, "activity": "Training 4 to 5 days a week", "shared_with_member": True})
    titles = [s["title"] for s in r.json()["schedule"]]
    assert "Prep starts" not in titles and titles[-1] == "After the show"
    assert client.get("/coaching/contest", headers=auth(m["token"])).json()["division"] == "Men's Physique"


def test_pt_session_log(client, gym):
    m = gym.join()
    client.put(f"/members/{m['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    assert client.post(f"/coach/clients/{m['id']}/sessions", headers=auth(gym.trainer), json={"duration_minutes": 60, "weight_kg": 70.5, "notes": "Squat 60x8"}).status_code == 201
    rec = client.get(f"/coach/clients/{m['id']}", headers=auth(gym.trainer)).json()
    assert rec["pt_sessions"][0]["weight_kg"] == 70.5
