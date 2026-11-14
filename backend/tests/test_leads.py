"""Leads: tracking enquiries, the public enquiry form, duplicates, joining, erasure and isolation."""
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from app.services.leads import purge_stale

from .conftest import Gym, SessionLocal, auth


@pytest.fixture()
def lgym(client, gym, platform_token):
    r = client.put(f"/platform/gyms/{gym.id}/modules", headers=auth(platform_token), json={"modules": {"leads": True}})
    assert r.status_code == 200, r.text
    return gym


def _add(client, gym, name="Ravi Kumar", phone=None, token=None, **extra):
    r = client.post("/gym/leads", headers=auth(token or gym.owner),
                    json={"full_name": name, "phone": phone or gym.next_phone(), **extra})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _enquire(client, gym, phone=None, name="Anita", **extra):
    body = {"name": name, "phone": phone or gym.next_phone(), "consent": True, **extra}
    return client.post(f"/auth/gym/{gym.code}/enquiry", json=body)


def _detail(client, gym, lead_id, token=None):
    r = client.get(f"/gym/leads/{lead_id}", headers=auth(token or gym.owner))
    assert r.status_code == 200, r.text
    return r.json()


def _today():
    return date.today()


# ---------------------------------------------------------------- the switch

def test_module_is_off_until_the_veltrix_team_switches_it_on(client, gym):
    assert client.get("/gym/leads", headers=auth(gym.owner)).status_code == 403
    assert client.get(f"/auth/gym/{gym.code}/enquiry").status_code == 404
    assert client.post(f"/auth/gym/{gym.code}/enquiry", json={"name": "A", "phone": gym.next_phone(), "consent": True}).status_code == 404


# ---------------------------------------------------------------- staff add and read

def test_phone_is_stored_encrypted_and_hashed(client, lgym, db):
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    row = db.execute(text("select phone_hash, phone_enc, phone_last4 from leads where id = :i"), {"i": lid}).mappings().first()
    assert phone not in row["phone_hash"] and phone not in row["phone_enc"]
    assert row["phone_last4"] == phone[-4:]
    listed = client.get("/gym/leads", headers=auth(lgym.owner)).json()["items"][0]
    assert listed["phone"].endswith(phone[-4:]) and phone not in listed["phone"]
    assert _detail(client, lgym, lid)["phone"] == phone


def test_new_lead_is_due_today_and_assigned_to_who_added_it(client, lgym):
    lid = _add(client, lgym, token=lgym.trainer)
    d = _detail(client, lgym, lid)
    assert d["stage"] == "new" and d["next_follow_up"] == _today().isoformat()
    assert d["assigned_name"] == "Tara Trainer"
    assert d["events"][0]["kind"] == "created"
    assert client.get("/gym/leads/summary", headers=auth(lgym.owner)).json()["due_today"] == 1


def test_duplicate_number_is_refused_and_check_flags_it(client, lgym):
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    r = client.post("/gym/leads", headers=auth(lgym.owner), json={"full_name": "Someone", "phone": f"+91 {phone[:5]} {phone[5:]}"})
    assert r.status_code == 409
    chk = client.post("/gym/leads/check", headers=auth(lgym.owner), json={"phone": phone}).json()
    assert chk["lead"]["id"] == lid and chk["member"] is None


def test_a_number_that_is_already_a_member_cannot_become_a_lead(client, lgym):
    m = lgym.join()
    r = client.post("/gym/leads", headers=auth(lgym.owner), json={"full_name": "Priya", "phone": m["phone"]})
    assert r.status_code == 409 and m["code"] in r.json()["detail"]
    chk = client.post("/gym/leads/check", headers=auth(lgym.owner), json={"phone": m["phone"]}).json()
    assert chk["member"]["member_code"] == m["code"] and chk["lead"] is None


def test_invalid_phone_and_past_follow_up_are_rejected(client, lgym):
    assert client.post("/gym/leads", headers=auth(lgym.owner), json={"full_name": "X", "phone": "12345"}).status_code == 422
    yesterday = (_today() - timedelta(days=1)).isoformat()
    r = client.post("/gym/leads", headers=auth(lgym.owner),
                    json={"full_name": "X", "phone": lgym.next_phone(), "next_follow_up": yesterday})
    assert r.status_code == 422


def test_search_by_name_last_four_and_full_number(client, lgym):
    phone = lgym.next_phone()
    _add(client, lgym, name="Karthik Raja", phone=phone)
    _add(client, lgym, name="Meena")
    h = auth(lgym.owner)
    assert client.get("/gym/leads?q=karth", headers=h).json()["total"] == 1
    assert client.get(f"/gym/leads?q={phone[-4:]}", headers=h).json()["total"] == 1
    assert client.get(f"/gym/leads?q={phone}", headers=h).json()["total"] == 1
    assert client.get("/gym/leads?stage=all", headers=h).json()["total"] == 2


def test_edit_changes_details_and_phone_with_duplicate_check(client, lgym):
    a = _add(client, lgym, name="A")
    other = lgym.next_phone()
    _add(client, lgym, name="B", phone=other)
    h = auth(lgym.owner)
    assert client.patch(f"/gym/leads/{a}", headers=h, json={"phone": other}).status_code == 409
    new = lgym.next_phone()
    assert client.patch(f"/gym/leads/{a}", headers=h, json={"phone": new, "full_name": "Arun", "interest": "Weight loss"}).status_code == 200
    d = _detail(client, lgym, a)
    assert d["phone"] == new and d["full_name"] == "Arun" and d["interest"] == "Weight loss"


# ---------------------------------------------------------------- follow-ups and stages

def test_logging_a_call_moves_new_to_contacted_and_sets_the_next_follow_up(client, lgym):
    lid = _add(client, lgym)
    nxt = (_today() + timedelta(days=3)).isoformat()
    r = client.post(f"/gym/leads/{lid}/log", headers=auth(lgym.trainer), json={"kind": "call", "note": "Wants evening slot", "next_follow_up": nxt})
    assert r.status_code == 201, r.text
    d = _detail(client, lgym, lid)
    assert d["stage"] == "contacted" and d["next_follow_up"] == nxt and d["last_contact_at"]
    kinds = [e["kind"] for e in d["events"]]
    assert "call" in kinds and "stage" in kinds


def test_a_null_follow_up_clears_it_and_a_missing_one_leaves_it(client, lgym):
    lid = _add(client, lgym)
    h = auth(lgym.owner)
    client.post(f"/gym/leads/{lid}/log", headers=h, json={"kind": "note", "note": "thinking about it"})
    assert _detail(client, lgym, lid)["next_follow_up"] == _today().isoformat()
    client.post(f"/gym/leads/{lid}/log", headers=h, json={"kind": "call", "next_follow_up": None})
    assert _detail(client, lgym, lid)["next_follow_up"] is None


def test_an_empty_note_and_a_past_follow_up_are_rejected(client, lgym):
    lid = _add(client, lgym)
    h = auth(lgym.owner)
    assert client.post(f"/gym/leads/{lid}/log", headers=h, json={"kind": "note", "note": "  "}).status_code == 422
    past = (_today() - timedelta(days=1)).isoformat()
    assert client.post(f"/gym/leads/{lid}/log", headers=h, json={"kind": "call", "next_follow_up": past}).status_code == 422


def test_stage_changes_lost_needs_a_reason_and_joined_cannot_be_set_by_hand(client, lgym):
    lid = _add(client, lgym)
    h = auth(lgym.owner)
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "joined"}).status_code == 422
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "nonsense"}).status_code == 422
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "lost"}).status_code == 422
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "trial_booked"}).status_code == 200
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "lost", "lost_reason": "price"}).status_code == 200
    d = _detail(client, lgym, lid)
    assert d["stage"] == "lost" and d["lost_reason"] == "price" and d["next_follow_up"] is None
    assert client.get("/gym/leads", headers=h).json()["total"] == 0      # the default view is open leads only
    assert client.get("/gym/leads?stage=lost", headers=h).json()["total"] == 1
    # reopen
    assert client.post(f"/gym/leads/{lid}/stage", headers=h, json={"stage": "contacted"}).status_code == 200
    assert _detail(client, lgym, lid)["lost_reason"] is None


def test_today_list_has_overdue_and_due_with_call_and_whatsapp_links(client, lgym, db):
    due = _add(client, lgym, name="Due Today")
    late = _add(client, lgym, name="Late One")
    _add(client, lgym, name="Later", next_follow_up=(_today() + timedelta(days=5)).isoformat())
    db.execute(text("update leads set next_follow_up = :d where id = :i"), {"d": _today() - timedelta(days=2), "i": late})
    db.commit()
    items = client.get("/gym/leads/today", headers=auth(lgym.trainer)).json()
    assert [i["full_name"] for i in items] == ["Late One", "Due Today"]
    assert items[0]["overdue"] is True and items[1]["due_today"] is True
    assert items[0]["tel"].startswith("tel:+91") and "wa.me/91" in items[0]["whatsapp_url"]
    s = client.get("/gym/leads/summary", headers=auth(lgym.owner)).json()
    assert s["overdue"] == 1 and s["due_today"] == 1 and s["open"] == 3
    assert due


# ---------------------------------------------------------------- roles

def test_trainer_can_work_leads_but_not_delete_or_see_the_numbers(client, lgym):
    lid = _add(client, lgym, token=lgym.trainer)
    assert client.get("/gym/leads", headers=auth(lgym.trainer)).status_code == 200
    assert client.delete(f"/gym/leads/{lid}", headers=auth(lgym.trainer)).status_code == 403
    assert client.get("/gym/leads/stats", headers=auth(lgym.trainer)).status_code == 403
    assert client.delete(f"/gym/leads/{lid}", headers=auth(lgym.owner)).status_code == 200
    assert client.get(f"/gym/leads/{lid}", headers=auth(lgym.owner)).status_code == 404


def test_members_cannot_use_leads(client, lgym):
    m = lgym.join()
    assert client.get("/gym/leads", headers=auth(m["token"])).status_code == 403


def test_assignee_must_be_a_team_member_of_this_gym(client, lgym):
    lid = _add(client, lgym)
    m = lgym.join()
    h = auth(lgym.owner)
    assert client.patch(f"/gym/leads/{lid}", headers=h, json={"assigned_to": m["id"]}).status_code == 404
    assert client.patch(f"/gym/leads/{lid}", headers=h, json={"assigned_to": lgym.trainer_id}).status_code == 200
    assert _detail(client, lgym, lid)["assigned_name"] == "Tara Trainer"
    assert client.get("/gym/leads?mine=true", headers=auth(lgym.trainer)).json()["total"] == 1
    assert client.get("/gym/leads?mine=true", headers=h).json()["total"] == 0


# ---------------------------------------------------------------- joining

def test_adding_the_person_as_a_member_marks_the_lead_joined(client, lgym):
    phone = lgym.next_phone()
    lid = _add(client, lgym, name="Dinesh", phone=phone)
    r = client.post("/members", headers=auth(lgym.trainer), json={"full_name": "Dinesh", "phone": phone})
    assert r.status_code == 201, r.text
    d = _detail(client, lgym, lid)
    assert d["stage"] == "joined" and d["member"]["member_code"] == r.json()["member_code"]
    assert d["next_follow_up"] is None and d["converted_at"]
    assert client.get("/gym/leads/today", headers=auth(lgym.owner)).json() == []
    assert client.post(f"/gym/leads/{lid}/stage", headers=auth(lgym.owner), json={"stage": "lost", "lost_reason": "price"}).status_code == 409


def test_a_lead_who_signs_up_from_the_join_link_is_marked_joined(client, lgym):
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    r = client.post("/auth/join", json={"gym_code": lgym.code, "first_name": "Sunil", "phone": phone, "pin": "2580",
                                         "pin_again": "2580", "consent": True})
    assert r.status_code == 201, r.text
    assert _detail(client, lgym, lid)["stage"] == "joined"


def test_adding_a_member_who_was_never_a_lead_is_unaffected(client, lgym):
    r = client.post("/members", headers=auth(lgym.owner), json={"full_name": "Walk In", "phone": lgym.next_phone()})
    assert r.status_code == 201
    assert client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["total"] == 0


def test_erasing_a_member_also_erases_the_lead_they_came_from(client, lgym, db):
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    r = client.post("/members", headers=auth(lgym.owner), json={"full_name": "Gone", "phone": phone})
    mid = r.json()["id"]
    assert client.post(f"/members/{mid}/erase", headers=auth(lgym.owner), json={"confirm": True}).status_code == 200
    assert client.get(f"/gym/leads/{lid}", headers=auth(lgym.owner)).status_code == 404
    assert db.execute(text("select count(*) from lead_events where lead_id = :i"), {"i": lid}).scalar() == 0


# ---------------------------------------------------------------- isolation

def test_one_gym_never_sees_another_gyms_leads(client, lgym, platform_token):
    other = Gym(client, platform_token)
    client.put(f"/platform/gyms/{other.id}/modules", headers=auth(platform_token), json={"modules": {"leads": True}})
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    assert client.get(f"/gym/leads/{lid}", headers=auth(other.owner)).status_code == 404
    assert client.delete(f"/gym/leads/{lid}", headers=auth(other.owner)).status_code == 404
    assert client.post(f"/gym/leads/{lid}/stage", headers=auth(other.owner), json={"stage": "contacted"}).status_code == 404
    assert client.get("/gym/leads?stage=all", headers=auth(other.owner)).json()["total"] == 0
    # the same person can be a lead at both gyms
    assert client.post("/gym/leads", headers=auth(other.owner), json={"full_name": "Same", "phone": phone}).status_code == 201
    assert client.post("/gym/leads/check", headers=auth(other.owner), json={"phone": phone}).json()["lead"]["id"] != lid


# ---------------------------------------------------------------- the public enquiry form

def test_public_form_shows_the_gym_and_creates_an_unassigned_lead(client, lgym):
    info = client.get(f"/auth/gym/{lgym.code}/enquiry").json()
    assert info["name"] == "Iron Temple" and "Gym membership" in info["interests"]
    phone = lgym.next_phone()
    r = _enquire(client, lgym, phone=phone, interest="Weight loss", message="Do you have a ladies batch?")
    assert r.status_code == 201 and r.json()["ok"] is True
    item = client.get("/gym/leads", headers=auth(lgym.trainer)).json()["items"][0]
    assert item["source"] == "enquiry_form" and item["from_form"] is True and item["assigned_to"] is None
    d = _detail(client, lgym, item["id"])
    assert d["consented"] is True and d["interest"] == "Weight loss" and d["notes"] == "Do you have a ladies batch?"
    assert d["next_follow_up"] == _today().isoformat() and d["phone"] == phone


def test_public_form_needs_consent_and_a_valid_number(client, lgym):
    assert client.post(f"/auth/gym/{lgym.code}/enquiry", json={"name": "A", "phone": lgym.next_phone(), "consent": False}).status_code == 422
    assert _enquire(client, lgym, phone="123").status_code == 422
    assert client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["total"] == 0


def test_public_form_source_tag_from_the_link(client, lgym):
    assert _enquire(client, lgym, src="instagram").status_code == 201
    assert _enquire(client, lgym, src="<script>").status_code == 201
    sources = {i["source"] for i in client.get("/gym/leads", headers=auth(lgym.owner)).json()["items"]}
    assert sources == {"instagram", "enquiry_form"}


def test_public_form_ignores_unknown_interest_text(client, lgym):
    assert _enquire(client, lgym, interest="whatever I typed").status_code == 201
    assert client.get("/gym/leads", headers=auth(lgym.owner)).json()["items"][0]["interest"] == ""


def test_public_form_hides_whether_a_number_is_known(client, lgym):
    phone = lgym.next_phone()
    first = _enquire(client, lgym, phone=phone)
    again = _enquire(client, lgym, phone=phone)
    member = lgym.join()
    as_member = _enquire(client, lgym, phone=member["phone"])
    assert first.status_code == again.status_code == as_member.status_code == 201
    assert first.json() == again.json() == as_member.json()
    items = client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["items"]
    assert len(items) == 1                       # one lead, no lead for the existing member
    d = _detail(client, lgym, items[0]["id"])
    assert [e["kind"] for e in d["events"]].count("reenquired") == 1


def test_a_lost_lead_who_enquires_again_comes_back(client, lgym):
    phone = lgym.next_phone()
    lid = _add(client, lgym, phone=phone)
    client.post(f"/gym/leads/{lid}/stage", headers=auth(lgym.owner), json={"stage": "lost", "lost_reason": "timing"})
    assert _enquire(client, lgym, phone=phone).status_code == 201
    d = _detail(client, lgym, lid)
    assert d["stage"] == "new" and d["lost_reason"] is None and d["next_follow_up"] == _today().isoformat()


def test_bots_that_fill_the_hidden_field_store_nothing(client, lgym):
    r = _enquire(client, lgym, website="http://spam.example")
    assert r.status_code == 201 and r.json()["ok"] is True
    assert client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["total"] == 0


def test_public_form_is_rate_limited_per_network(client, lgym):
    for _ in range(8):
        assert _enquire(client, lgym).status_code == 201
    assert _enquire(client, lgym).status_code == 429


def test_public_form_is_per_gym(client, lgym, platform_token):
    other = Gym(client, platform_token)             # leads not switched on there
    assert _enquire(client, other).status_code == 404
    assert client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["total"] == 0


def test_a_paused_gym_has_no_public_form(client, lgym, db):
    db.execute(text("update tenants set active = false where id = :t"), {"t": lgym.id})
    db.commit()
    try:
        assert client.get(f"/auth/gym/{lgym.code}/enquiry").status_code == 404
    finally:
        db.execute(text("update tenants set active = true where id = :t"), {"t": lgym.id})
        db.commit()


# ---------------------------------------------------------------- the owner's numbers and clean-up

def test_owner_numbers_by_source_and_lost_reason(client, lgym):
    h = auth(lgym.owner)
    p1 = lgym.next_phone()
    _add(client, lgym, phone=p1, source="instagram")
    _add(client, lgym, source="instagram")
    walk = _add(client, lgym, source="walk_in")
    client.post(f"/gym/leads/{walk}/stage", headers=h, json={"stage": "lost", "lost_reason": "price"})
    client.post("/members", headers=h, json={"full_name": "J", "phone": p1})
    s = client.get("/gym/leads/stats?days=30", headers=h).json()
    assert s["leads"] == 3 and s["joined"] == 1 and s["conversion_pct"] == 33.3 and s["open_now"] == 1
    insta = next(x for x in s["by_source"] if x["source"] == "instagram")
    assert insta["leads"] == 2 and insta["joined"] == 1 and insta["pct"] == 50.0
    assert s["lost_reasons"] == [{"reason": "price", "count": 1}]
    assert s["by_stage"]["joined"] == 1


def test_stats_with_no_leads_is_zero_not_an_error(client, lgym):
    s = client.get("/gym/leads/stats", headers=auth(lgym.owner)).json()
    assert s["leads"] == 0 and s["conversion_pct"] == 0.0 and s["avg_days_to_join"] is None


def test_lost_leads_untouched_for_a_year_are_purged_but_open_ones_are_kept(client, lgym, db):
    old_lost = _add(client, lgym, name="Old lost")
    old_open = _add(client, lgym, name="Old open")
    recent_lost = _add(client, lgym, name="Recent lost")
    for lid in (old_lost, recent_lost):
        client.post(f"/gym/leads/{lid}/stage", headers=auth(lgym.owner), json={"stage": "lost", "lost_reason": "other"})
    db.execute(text("update leads set updated_at = now() - interval '400 days' where id in (:a, :b)"), {"a": old_lost, "b": old_open})
    db.commit()
    with SessionLocal() as s:
        assert purge_stale(s) == 1
        s.commit()
    names = {i["full_name"] for i in client.get("/gym/leads?stage=all", headers=auth(lgym.owner)).json()["items"]}
    assert names == {"Old open", "Recent lost"}
