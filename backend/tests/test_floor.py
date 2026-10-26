"""Attendance, streaks and trainer shifts."""
from sqlalchemy import text

from .conftest import GYM_POS, auth

FAR = {"latitude": 12.99, "longitude": 77.62}


def _age_session(db, user_id, minutes):
    """Pretend the member checked in `minutes` ago and last pinged 60 s ago."""
    db.execute(text("""
        update attendance_sessions set entered_at = now() - make_interval(mins => :m),
               last_seen_at = now() - interval '60 seconds'
        where user_id = :u
    """), {"m": minutes, "u": user_id})
    db.commit()


def test_checkin_requires_geofence(client, gym):
    m = gym.join()
    r = client.post("/attendance/checkin", headers=auth(m["token"]), json=FAR)
    assert r.status_code == 403 and "m from the gym" in r.json()["detail"]
    assert client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS).json()["checked_in"] is True


def test_rapid_pings_do_not_add_time(client, gym):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    for _ in range(20):
        s = client.post("/attendance/ping", headers=auth(m["token"]), json=GYM_POS).json()
    assert s["app_minutes"] == 0  # 20 pings in under a second earn under a second


def test_ping_credit_is_capped(client, gym, db):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    db.execute(text("update attendance_sessions set last_seen_at = now() - interval '2 hours' where user_id = :u"), {"u": m["id"]})
    db.commit()
    s = client.post("/attendance/ping", headers=auth(m["token"]), json=GYM_POS).json()
    assert s["app_minutes"] == 2  # capped at 120 s however long the gap


def test_workout_minutes_cannot_exceed_time_at_gym(client, gym):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    r = client.post("/attendance/workouts", headers=auth(m["token"]), json={"kind": "cardio", "minutes": 45})
    assert r.status_code == 409
    assert client.post("/attendance/workouts", headers=auth(m["token"]), json={"kind": "cardio", "minutes": 8}).status_code == 200


def test_short_workouts_do_not_count(client, gym, db):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    _age_session(db, m["id"], 60)
    for _ in range(4):
        s = client.post("/attendance/workouts", headers=auth(m["token"]), json={"kind": "other", "minutes": 1}).json()
    assert s["workouts_logged"] == 4 and s["workouts_today"] == 0


def test_streak_qualifies_with_real_time_and_work(client, gym, db):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    _age_session(db, m["id"], 60)
    for _ in range(4):
        client.post("/attendance/workouts", headers=auth(m["token"]), json={"kind": "strength", "minutes": 10})
    db.execute(text("update attendance_sessions set app_seconds = 14 * 60, last_seen_at = now() - interval '90 seconds' where user_id = :u"), {"u": m["id"]})
    db.commit()
    s = client.post("/attendance/ping", headers=auth(m["token"]), json=GYM_POS).json()
    assert s["qualified_today"] is True and s["current_streak"] == 1


def test_leaving_geofence_ends_visit(client, gym):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    s = client.post("/attendance/ping", headers=auth(m["token"]), json=FAR).json()
    assert s["checked_in"] is False


def test_trainer_shift_flow(client, gym):
    assert client.post("/shifts/clock-in", headers=auth(gym.trainer), json=FAR).status_code == 403
    assert client.post("/shifts/clock-in", headers=auth(gym.trainer), json=GYM_POS).status_code == 200
    assert client.post("/shifts/clock-in", headers=auth(gym.trainer), json=GYM_POS).status_code == 409
    assert client.get("/shifts/me", headers=auth(gym.trainer)).json()["shift"] is not None
    assert client.post("/shifts/clock-out", headers=auth(gym.trainer)).status_code == 200
    assert client.post("/shifts/clock-out", headers=auth(gym.trainer)).status_code == 409
    report = client.get("/shifts/report", headers=auth(gym.owner)).json()
    assert report["totals"][0]["shifts"] == 1


def test_owner_day_view(client, gym):
    m = gym.join()
    client.post("/attendance/checkin", headers=auth(m["token"]), json=GYM_POS)
    rows = client.get("/attendance/day", headers=auth(gym.owner)).json()
    assert rows[0]["full_name"] == "Priya"
