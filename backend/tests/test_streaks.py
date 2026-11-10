"""Streaks: up to N rest days in any 7 days (any days, together or apart), and freezes that cover extra misses."""
from datetime import date, timedelta

from sqlalchemy import text

from app.services.streaks import Streak, count_day, streak_state

from .conftest import auth

D0 = date(2026, 11, 2)  # a Monday


def run(pattern: str, rest: int = 2, start: date = D0) -> Streak:
    """pattern: 'x' = trained, '.' = rest day, read left to right from `start`."""
    s = Streak()
    for i, c in enumerate(pattern):
        if c == "x":
            s = count_day(s, start + timedelta(days=i), rest)
    return s


def test_weekend_off_keeps_the_streak():
    assert run("xxxxx..xxxxx..x").current == 11


def test_rest_days_can_be_apart_or_together():
    assert run("x.xxx.xx.xxx.xx").current == 11      # never more than two rest days in any 7, apart
    assert run("xx..xxxxx..xxx").current == 10       # two together, then two together


def test_a_third_rest_day_in_7_days_breaks_it():
    assert run("x.x.x.x").current == 1               # Tue, Thu, Sat off: 3 misses in 7 days
    assert run("xxx...x").current == 1               # three in a row


def test_zero_rest_days_means_every_day():
    assert run("xxx.x", rest=0).current == 1
    assert run("xxxxx", rest=0).current == 5


def test_freezes_are_earned_and_used_automatically():
    s = run("x" * 14)
    assert s.freezes == 1 and s.progress == 0
    s2 = count_day(s, D0 + timedelta(days=17), rest=2)   # 3 days off: one more than allowed, the freeze covers it
    assert s2.current == 15 and s2.freezes == 0 and s2.froze == 1
    s3 = count_day(s2, D0 + timedelta(days=21), rest=2)  # 3 more days off with no freeze left
    assert s3.current == 1


def test_state_tells_the_member_when_to_train():
    s = run("xxxxx")                    # Mon to Fri
    sat, sun, mon, tue = (D0 + timedelta(days=i) for i in (5, 6, 7, 8))
    assert streak_state(s, D0 + timedelta(days=4), 2)["status"] == "done"
    st = streak_state(s, sat, 2)
    assert st["status"] == "resting" and st["keep_by"] == mon.isoformat() and st["rest_days_left"] == 2
    assert streak_state(s, sun, 2)["rest_days_left"] == 1
    assert streak_state(s, mon, 2)["status"] == "due"
    assert streak_state(s, tue, 2)["current"] == 0


def test_state_shows_a_freeze_covering_today():
    s = run("x" * 14)                   # earns a freeze
    last = D0 + timedelta(days=13)
    assert streak_state(s, last + timedelta(days=3), 2)["status"] == "frozen"
    assert streak_state(s, last + timedelta(days=4), 2)["status"] == "due"


def test_gym_setting_and_member_status(client, gym, db):
    s = client.get("/gym/settings", headers=auth(gym.owner)).json()
    assert s["streak_rest_days"] == 2
    body = {k: s[k] for k in ("name", "phone", "address", "gstin", "gst_rate", "prices_include_gst", "invoice_prefix", "timezone", "autopilot_plans")}
    assert client.put("/gym/settings", headers=auth(gym.owner), json={**body, "streak_rest_days": 4}).status_code == 422
    assert client.put("/gym/settings", headers=auth(gym.owner), json={**body, "streak_rest_days": 1}).status_code == 200
    m = gym.join()
    db.execute(text("""insert into member_streaks (user_id, tenant_id, current_streak, longest_streak, last_qualified_on,
                                                   start_on, keep_by) values (:u, :t, 7, 9, (now() at time zone 'Asia/Kolkata')::date - 2, (now() at time zone 'Asia/Kolkata')::date - 8, (now() at time zone 'Asia/Kolkata')::date)"""),
               {"u": m["id"], "t": gym.id})
    db.commit()
    me = client.get("/attendance/me", headers=auth(m["token"])).json()
    assert me["current_streak"] == 7 and me["streak"]["status"] == "due" and me["streak"]["rest_days_allowed"] == 1
    floor = client.get("/attendance/streaks", headers=auth(gym.trainer)).json()
    assert floor["counts"]["due"] == 1 and floor["members"][0]["current"] == 7
    ov = client.get("/dashboard/overview", headers=auth(gym.trainer)).json()
    assert ov["kpi"]["streaks_alive"] == 1 and ov["kpi"]["streaks_due_today"] == 1
    due = client.get("/dashboard/drill/streak_due", headers=auth(gym.trainer)).json()
    assert due["rows"][0]["current_streak"] == 7
