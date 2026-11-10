"""Badges, owner-set rewards (default: 90-day streak = a free store item) and handing rewards over."""
from sqlalchemy import text

from .conftest import GYM_POS, auth


def _streak(db, gym, m, days):
    db.execute(text("""insert into member_streaks (user_id, tenant_id, current_streak, longest_streak, last_qualified_on,
                                                   start_on, keep_by) values (:u, :t, :n, :n, (now() at time zone 'Asia/Kolkata')::date, (now() at time zone 'Asia/Kolkata')::date - :n + 1, (now() at time zone 'Asia/Kolkata')::date + 3)
                       on conflict (user_id) do update set current_streak = :n, longest_streak = :n"""),
               {"u": m["id"], "t": gym.id, "n": days})
    db.commit()


def test_new_gym_has_the_90_day_reward(client, gym):
    rewards = client.get("/gym/rewards", headers=auth(gym.owner)).json()
    assert [(r["kind"], r["threshold"], r["gift"]) for r in rewards] == [("streak", 90, "store_item")]
    assert client.get("/gym/rewards", headers=auth(gym.trainer)).status_code == 403


def test_badges_from_visits_and_streaks(client, gym, db):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    _streak(db, gym, m, 8)
    a = client.get("/me/achievements", headers=auth(m["token"])).json()
    earned = {b["key"] for b in a["badges"] if b["earned_at"]}
    assert {"first_visit", "streak_7"} <= earned and "streak_30" not in earned
    s30 = next(b for b in a["badges"] if b["key"] == "streak_30")
    assert s30["progress"] == 8 and s30["target"] == 30
    assert a["streak"]["freeze_every"] == 14


def test_ninety_day_streak_earns_a_free_store_item(client, gym, db):
    item = client.post("/shop/inventory", headers=auth(gym.owner), json={"name": "Whey Shake", "price_inr": 120, "stock": 3}).json()["id"]
    m = gym.join()
    _streak(db, gym, m, 89)
    assert client.get("/me/achievements", headers=auth(m["token"])).json()["earned_rewards"] == []
    _streak(db, gym, m, 90)
    mine = client.get("/me/achievements", headers=auth(m["token"])).json()["earned_rewards"]
    assert len(mine) == 1 and mine[0]["status"] == "earned"
    assert client.get("/dashboard/overview", headers=auth(gym.trainer)).json()["kpi"]["rewards_due"] == 1
    rid = mine[0]["id"]
    assert client.post(f"/member-rewards/{rid}/give", headers=auth(gym.trainer), json={}).status_code == 422
    r = client.post(f"/member-rewards/{rid}/give", headers=auth(gym.trainer), json={"item_id": item})
    assert r.status_code == 200 and r.json()["item_name"] == "Whey Shake"
    assert client.post(f"/member-rewards/{rid}/give", headers=auth(gym.trainer), json={"item_id": item}).status_code == 409
    assert db.execute(text("select stock from inventory_items where id = :i"), {"i": item}).scalar() == 2
    # Earned once per streak: checking again doesn't add another.
    client.get("/me/achievements", headers=auth(m["token"]))
    assert len(client.get(f"/members/{m['id']}/achievements", headers=auth(gym.owner)).json()["earned_rewards"]) == 1


def test_owner_sets_custom_rewards(client, gym):
    r = client.post("/gym/rewards", headers=auth(gym.owner), json={"name": "First 10 visits", "kind": "visits", "threshold": 1,
                                                                   "gift": "custom", "gift_text": "Free T-shirt"})
    assert r.status_code == 201
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    mine = client.get("/me/achievements", headers=auth(m["token"])).json()["earned_rewards"]
    assert [x["name"] for x in mine] == ["First 10 visits"]
    rid = mine[0]["id"]
    assert client.post(f"/member-rewards/{rid}/give", headers=auth(gym.owner), json={}).status_code == 200
