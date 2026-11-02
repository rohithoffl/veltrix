"""Trainers get the gym dashboard, every member and renewal reminders, without money."""
from .conftest import auth


def _pay(client, gym, m, method="upi"):
    r = client.post("/billing/payments", headers=auth(gym.owner),
                    json={"member_id": m["id"], "plan_id": gym.plans["Monthly"]["id"], "method": method})
    assert r.status_code == 201, r.text


def test_trainer_dashboard_has_no_money(client, gym):
    m = gym.join()
    _pay(client, gym, m)
    owner = client.get("/dashboard/overview", headers=auth(gym.owner)).json()
    trainer = client.get("/dashboard/overview", headers=auth(gym.trainer)).json()
    assert owner["money"] is True and owner["payment_methods"][0]["total"] == 150000
    assert trainer["money"] is False and trainer["revenue"] == []
    assert trainer["kpi"]["revenue_month_paise"] is None and trainer["kpi"]["active_members"] == 1
    assert trainer["payment_methods"] == [{"key": "upi", "count": 1}]
    month = owner["revenue"][-1]["key"]
    assert client.get(f"/dashboard/drill/revenue?key={month}", headers=auth(gym.trainer)).status_code == 403
    method = client.get("/dashboard/drill/method?key=upi", headers=auth(gym.trainer)).json()
    assert "amount_paise" not in method["columns"] and "amount_paise" not in method["rows"][0]
    assert client.get("/dashboard/drill/expiring", headers=auth(gym.trainer)).status_code == 200


def test_trainer_sees_all_members_without_payments(client, gym):
    mine, other = gym.join(name="Assigned"), gym.join(name="Someone Else")
    client.put(f"/members/{mine['id']}/coach", headers=auth(gym.owner), json={"trainer_id": gym.trainer_id})
    _pay(client, gym, other, "cash")
    lst = client.get("/members", headers=auth(gym.trainer)).json()
    assert {x["full_name"] for x in lst["items"]} == {"Assigned", "Someone Else"}
    d = client.get(f"/members/{other['id']}", headers=auth(gym.trainer)).json()
    assert d["can_manage"] is False and d["payments"] == []
    assert d["subscriptions"] and "price_inr" not in d["subscriptions"][0]
    assert client.get(f"/members/{other['id']}", headers=auth(gym.owner)).json()["payments"]
    assert client.get("/reminders/renewals", headers=auth(gym.trainer)).status_code == 200
    assert client.get("/attendance/day", headers=auth(gym.trainer)).status_code == 200
    assert client.get("/attendance/streaks", headers=auth(gym.trainer)).status_code == 200
    assert client.get("/attendance/streaks", headers=auth(mine["token"])).status_code == 403
