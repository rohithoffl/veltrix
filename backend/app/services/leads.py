"""Leads: people who enquired but have not joined. Shared by the staff screens and the public enquiry form."""
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..crypto import encrypt_phone, phone_hash

STAGES = ("new", "contacted", "trial_booked", "trial_done", "joined", "lost")
OPEN_STAGES = ("new", "contacted", "trial_booked", "trial_done")
SOURCES = ("walk_in", "phone_call", "instagram", "facebook", "google", "whatsapp", "poster", "referral",
           "website", "enquiry_form", "other")
# What the public link may tag a lead with (the "?src=" part of a link the gym posts on one channel).
PUBLIC_SOURCES = ("instagram", "facebook", "google", "whatsapp", "poster", "website")
LOST_REASONS = ("price", "location", "timing", "not_interested", "no_response", "other")
INTERESTS = ("Gym membership", "Personal training", "Group classes (Zumba, yoga...)", "Weight loss", "Muscle building",
             "Just looking around")
STAGE_LABEL = {"new": "New", "contacted": "Contacted", "trial_booked": "Trial booked", "trial_done": "Trial done",
               "joined": "Joined", "lost": "Lost"}

PUBLIC_PER_IP_PER_HOUR = 8
PUBLIC_PER_GYM_PER_HOUR = 60
PURGE_LOST_AFTER_DAYS = 365


def add_event(db, tenant_id: str, lead_id: str, kind: str, body: str = "", actor_id: str | None = None,
              from_stage: str | None = None, to_stage: str | None = None) -> None:
    db.execute(
        text("""
            insert into lead_events (tenant_id, lead_id, kind, body, from_stage, to_stage, actor_id)
            values (:t, :l, :k, :b, :fs, :ts, :a)
        """),
        {"t": tenant_id, "l": lead_id, "k": kind, "b": body.strip(), "fs": from_stage, "ts": to_stage, "a": actor_id},
    )


def find_lead_by_phone(db, tenant_id: str, phone10: str):
    return db.execute(
        text("select id, full_name, stage, member_id from leads where tenant_id = :t and phone_hash = :p"),
        {"t": tenant_id, "p": phone_hash(tenant_id, phone10)},
    ).mappings().first()


def find_member_by_phone(db, tenant_id: str, phone10: str):
    return db.execute(
        text("select id, full_name, member_code, active from users where tenant_id = :t and role = 'member' and phone_hash = :p"),
        {"t": tenant_id, "p": phone_hash(tenant_id, phone10)},
    ).mappings().first()


def create_lead(db, tenant_id: str, *, full_name: str, phone10: str, source: str, interest: str = "", notes: str = "",
                next_follow_up=None, assigned_to: str | None = None, created_by: str | None = None,
                consent: bool = False) -> str:
    """Inserts the lead and its first timeline entry. Raises 409 if the number is already a lead at this gym."""
    try:
        with db.begin_nested():
            row = db.execute(
                text("""
                    insert into leads (tenant_id, full_name, phone_hash, phone_enc, phone_last4, source, interest, notes,
                                       next_follow_up, assigned_to, created_by, consent_at)
                    values (:t, :n, :ph, :pe, :p4, :s, :i, :no, :nf, :a, :c, case when :co then now() else null end)
                    returning id
                """),
                {"t": tenant_id, "n": full_name.strip(), "ph": phone_hash(tenant_id, phone10), "pe": encrypt_phone(phone10),
                 "p4": phone10[-4:], "s": source, "i": interest.strip(), "no": notes.strip(), "nf": next_follow_up,
                 "a": assigned_to, "c": created_by, "co": consent},
            ).mappings().first()
    except IntegrityError:
        raise HTTPException(409, "That number is already in your leads. Search for it to open the existing lead.")
    lead_id = str(row["id"])
    add_event(db, tenant_id, lead_id, "created", f"Added from {source.replace('_', ' ')}", created_by)
    return lead_id


def reenquiry(db, tenant_id: str, lead, today, message: str = "") -> None:
    """The same number enquired again: note it on the lead, and put a lost or old lead back in front of the team."""
    note = ("Enquired again through the form. " + message).strip()
    add_event(db, tenant_id, str(lead["id"]), "reenquired", note)
    if lead["stage"] == "lost":
        db.execute(
            text("""
                update leads set stage = 'new', lost_reason = null, next_follow_up = :d, updated_at = now()
                where id = :l and tenant_id = :t
            """),
            {"d": today, "l": lead["id"], "t": tenant_id},
        )
        add_event(db, tenant_id, str(lead["id"]), "stage", "Reopened because they enquired again", None, "lost", "new")
    elif lead["stage"] != "joined":
        db.execute(
            text("""
                update leads set next_follow_up = least(coalesce(next_follow_up, :d), :d), updated_at = now()
                where id = :l and tenant_id = :t
            """),
            {"d": today, "l": lead["id"], "t": tenant_id},
        )


def mark_joined(db, tenant_id: str, phone10: str, member_id: str, actor_id: str | None = None) -> None:
    """
    Called when a member account is created (by staff or by the member from the join link). If that number is a lead,
    the lead becomes Joined and is linked to the member. Never blocks the sign-up: it does nothing when there is no lead.
    """
    row = db.execute(
        text("""
            update leads set stage = 'joined', member_id = :m, converted_at = now(), next_follow_up = null,
                   lost_reason = null, updated_at = now()
            where tenant_id = :t and phone_hash = :p and stage <> 'joined'
            returning id, stage
        """),
        {"m": member_id, "t": tenant_id, "p": phone_hash(tenant_id, phone10)},
    ).mappings().first()
    if row:
        add_event(db, tenant_id, str(row["id"]), "joined", "Became a member", actor_id, None, "joined")


def purge_stale(db) -> int:
    """Daily clean-up: a lost lead nobody touched for a year is personal data we no longer need."""
    return db.execute(
        text(f"""
            delete from leads where stage = 'lost' and updated_at < now() - interval '{PURGE_LOST_AFTER_DAYS} days'
        """)
    ).rowcount
