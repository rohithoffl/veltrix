"""Facilities (steam, sauna...) included in packages: allowance rules, front-desk visits, undo, isolation."""
from datetime import timedelta

import pytest
from sqlalchemy import text

from .conftest import auth


@pytest.fixture()
def fgym(client, gym, platform_token):
    r = client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"facilities": True}})
    assert r.status_code == 200, r.text
    return gym


def _facility(client, gym, name="Steam"):
    r = client.post("/gym/facilities", headers=auth(gym.owner), json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _include(client, gym, plan="Monthly", facility=None, count=3, period="package", window_days=None):
    r = client.put(f"/gym/facilities/plans/{gym.plans[plan]['id']}", headers=auth(gym.owner),
                   json={"items": [{"facility_id": facility, "count": count, "period": period, "window_days": window_days}]})
    assert r.status_code == 200, r.text


def _sell(client, gym, member, plan="Monthly"):
    r = client.post("/billing/payments", headers=auth(gym.owner),
                    json={"member_id": member["id"], "plan_id": gym.plans[plan]["id"], "method": "cash"})
    assert r.status_code == 201, r.text


def _visit(client, gym, member, facility, token=None):
    return client.post("/gym/facilities/visits", headers=auth(token or gym.trainer),
                       json={"member_id": member["id"], "facility_id": facility})


def _age(db, hours=1):
    """Move every visit back so the two-minute double-tap guard does not interfere."""
    db.execute(text("update facility_visits set visited_at = visited_at - make_interval(hours => :h)"), {"h": hours})
    db.commit()


def test_module_is_off_until_the_veltrix_team_switches_it_on(client, gym):
    assert client.get("/gym/facilities", headers=auth(gym.owner)).status_code == 403


def test_fifteen_visits_per_package(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=15)
    m = gym.join()
    _sell(client, gym, m)
    for i in range(15):
        r = _visit(client, gym, m, steam)
        assert r.status_code == 201, r.text
        assert r.json()["remaining"] == 14 - i
        _age(db)
    r = _visit(client, gym, m, steam)
    assert r.status_code == 409 and "visits in this package are used" in r.json()["detail"]
    status = client.get(f"/gym/facilities/members/{m['id']}", headers=auth(gym.owner)).json()
    assert status["items"][0]["used"] == 15 and status["items"][0]["remaining"] == 0


def test_package_without_the_facility_is_refused(client, fgym):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, "Monthly", steam)
    m = gym.join()
    _sell(client, gym, m, "Quarterly")
    r = _visit(client, gym, m, steam)
    assert r.status_code == 409 and "does not include" in r.json()["detail"]
    nobody = gym.join("Nina")
    assert _visit(client, gym, nobody, steam).status_code == 409


def test_expired_or_cancelled_subscription_gets_no_access(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=5)
    m = gym.join()
    _sell(client, gym, m)
    db.execute(text("update subscriptions set ends_on = current_date - 1, starts_on = current_date - 31 where user_id = :u"), {"u": m["id"]})
    db.commit()
    assert _visit(client, gym, m, steam).status_code == 409
    db.execute(text("update subscriptions set ends_on = current_date + 10, status = 'cancelled' where user_id = :u"), {"u": m["id"]})
    db.commit()
    assert _visit(client, gym, m, steam).status_code == 409


def test_window_days_from_first_visit(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=15, window_days=15)
    m = gym.join()
    _sell(client, gym, m)
    assert _visit(client, gym, m, steam).status_code == 201
    db.execute(text("update facility_visits set visited_on = current_date - 20"))
    db.commit()
    _age(db, 480)
    r = _visit(client, gym, m, steam)
    assert r.status_code == 409 and "window" in r.json()["detail"]
    db.execute(text("update facility_visits set visited_on = current_date - 5"))
    db.commit()
    assert _visit(client, gym, m, steam).status_code == 201


def test_once_per_day(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=1, period="day")
    m = gym.join()
    _sell(client, gym, m)
    assert _visit(client, gym, m, steam).status_code == 201
    _age(db)
    assert _visit(client, gym, m, steam).status_code == 409
    db.execute(text("update facility_visits set visited_on = current_date - 1"))
    db.commit()
    assert _visit(client, gym, m, steam).status_code == 201


def test_per_month_resets_on_the_first(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, "Quarterly", steam, count=2, period="month")
    m = gym.join()
    _sell(client, gym, m, "Quarterly")
    assert _visit(client, gym, m, steam).status_code == 201
    _age(db)
    assert _visit(client, gym, m, steam).status_code == 201
    _age(db)
    assert _visit(client, gym, m, steam).status_code == 409
    # the same visits, but in last month, no longer count
    db.execute(text("update facility_visits set visited_on = date_trunc('month', current_date)::date - 3"))
    db.commit()
    assert _visit(client, gym, m, steam).status_code == 201


def test_unlimited(client, fgym, db):
    gym = fgym
    sauna = _facility(client, gym, "Sauna")
    _include(client, gym, facility=sauna, count=None)
    m = gym.join()
    _sell(client, gym, m)
    for _ in range(4):
        r = _visit(client, gym, m, sauna)
        assert r.status_code == 201 and r.json()["remaining"] is None
        _age(db)
    # a window makes no sense without a count
    r = client.put(f"/gym/facilities/plans/{gym.plans['Monthly']['id']}", headers=auth(gym.owner),
                   json={"items": [{"facility_id": sauna, "count": None, "period": "package", "window_days": 10}]})
    assert r.status_code == 422


def test_double_tap_is_blocked(client, fgym):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=5)
    m = gym.join()
    _sell(client, gym, m)
    assert _visit(client, gym, m, steam).status_code == 201
    r = _visit(client, gym, m, steam)
    assert r.status_code == 409 and "just recorded" in r.json()["detail"]


def test_undo_rules(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=1)
    m = gym.join()
    _sell(client, gym, m)
    vid = _visit(client, gym, m, steam).json()["id"]
    assert _visit(client, gym, m, steam).status_code == 409
    assert client.post(f"/gym/facilities/visits/{vid}/undo", headers=auth(gym.trainer)).status_code == 200
    assert client.post(f"/gym/facilities/visits/{vid}/undo", headers=auth(gym.trainer)).status_code == 409
    _age(db)
    vid2 = _visit(client, gym, m, steam).json()["id"]  # the undone visit no longer counts
    _age(db)
    assert client.post(f"/gym/facilities/visits/{vid2}/undo", headers=auth(gym.trainer)).status_code == 403  # too old
    assert client.post(f"/gym/facilities/visits/{vid2}/undo", headers=auth(gym.owner)).status_code == 200
    log = client.get("/gym/facilities/visits", headers=auth(gym.owner)).json()
    assert log["count"] == 0 and len(log["items"]) == 2


def test_member_view_and_permissions(client, fgym):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=15, window_days=15)
    m = gym.join()
    _sell(client, gym, m)
    _visit(client, gym, m, steam)
    me = client.get("/gym/facilities/me", headers=auth(m["token"])).json()
    assert me["items"][0]["facility_name"] == "Steam" and me["items"][0]["remaining"] == 14
    assert "15 visits per package" in me["items"][0]["rule"] and "15 days" in me["items"][0]["rule"]
    assert len(me["recent"]) == 1
    assert client.post("/gym/facilities/visits", headers=auth(m["token"]),
                       json={"member_id": m["id"], "facility_id": steam}).status_code == 403
    assert client.post("/gym/facilities", headers=auth(gym.trainer), json={"name": "Ice"}).status_code == 403
    assert client.get("/gym/facilities", headers=auth(m["token"])).status_code == 403


def test_plans_list_shows_included_facilities(client, fgym):
    gym = fgym
    steam = _facility(client, gym)
    _include(client, gym, facility=steam, count=15)
    plans = {p["name"]: p for p in client.get("/gym/plans", headers=auth(gym.owner)).json()}
    assert plans["Monthly"]["facilities"][0]["name"] == "Steam"
    assert plans["Quarterly"]["facilities"] == []


def test_names_unique_delete_guard_and_erase(client, fgym, db):
    gym = fgym
    steam = _facility(client, gym)
    assert client.post("/gym/facilities", headers=auth(gym.owner), json={"name": " steam "}).status_code == 409
    _include(client, gym, facility=steam, count=5)
    m = gym.join()
    _sell(client, gym, m)
    _visit(client, gym, m, steam)
    assert client.delete(f"/gym/facilities/{steam}", headers=auth(gym.owner)).status_code == 409
    r = client.put(f"/gym/facilities/{steam}", headers=auth(gym.owner), json={"name": "Steam", "active": False})
    assert r.status_code == 200
    _age(db)
    assert _visit(client, gym, m, steam).status_code == 409  # switched off
    r = client.post(f"/members/{m['id']}/erase", headers=auth(gym.owner), json={"confirm": True})
    assert r.status_code == 200, r.text
    assert db.execute(text("select count(*) from facility_visits where member_id = :m"), {"m": m["id"]}).scalar() == 0
    empty = _facility(client, gym, "Ice bath")
    assert client.delete(f"/gym/facilities/{empty}", headers=auth(gym.owner)).status_code == 200


def test_other_gyms_data_is_invisible(client, fgym, platform_token):
    from .conftest import Gym
    gym = fgym
    steam = _facility(client, gym)
    other = Gym(client, platform_token)
    client.put(f"/platform/gyms/{other.id}/modules", headers=auth(platform_token), json={"modules": {"facilities": True}})
    assert client.get("/gym/facilities", headers=auth(other.owner)).json() == []
    assert client.put(f"/gym/facilities/{steam}", headers=auth(other.owner), json={"name": "X", "active": True}).status_code == 404
    assert client.delete(f"/gym/facilities/{steam}", headers=auth(other.owner)).status_code == 404
    m = other.join()
    assert _visit(client, other, m, steam, other.trainer).status_code == 404
    r = client.put(f"/gym/facilities/plans/{other.plans['Monthly']['id']}", headers=auth(other.owner),
                   json={"items": [{"facility_id": steam, "count": 1}]})
    assert r.status_code == 404
