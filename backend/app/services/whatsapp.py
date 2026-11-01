"""
WhatsApp messages, through one of two providers:

- **Meta WhatsApp Cloud API** (WHATSAPP_PHONE_NUMBER_ID / WHATSAPP_TOKEN), or a gym's own Meta number.
- **Twilio** (TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_WHATSAPP_FROM). Its free Sandbox needs no
  Facebook account: good for demos. With TWILIO_CONTENT_SID_* set, approved Twilio templates are used;
  without them the message is sent as plain text, which WhatsApp only delivers within 24 hours of the
  member messaging the number (joining the Sandbox counts).

If both are configured, a gym's own Meta number wins, then the shared Meta number, then Twilio.

Messages a business starts must use a template that Meta has approved. Veltrix uses two (names come
from the WA_TEMPLATE_* env vars; their exact wording is in DEPLOY.md):

  welcome  body params: {{1}} member's first name, {{2}} gym name, {{3}} member ID, {{4}} sign-in link
  renewal  body params: {{1}} member's first name, {{2}} gym name, {{3}} membership end date

Messages go from the gym's own WhatsApp Business number if one is saved, otherwise from Veltrix's
shared number (WHATSAPP_PHONE_NUMBER_ID / WHATSAPP_TOKEN). Every attempt is logged in `notifications`,
and a message about the same thing (kind + ref) is never sent twice to the same member.
"""
import logging
from datetime import timedelta

import requests
from sqlalchemy import text

from ..common import today_for
from ..config import settings
from ..crypto import decrypt_phone, decrypt_text
from ..db import SessionLocal
from ..tiers import has_feature

log = logging.getLogger("veltrix.whatsapp")
GRAPH = "https://graph.facebook.com"


TWILIO_API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"

# Plain-text versions of the two templates, used by Twilio when no approved template is configured.
TEXTS = {
    "welcome": "Hi {0}, your membership account at {1} is ready. Your member ID is {2}. "
               "Sign in any time to check in, see your plan and track your streak: {3}",
    "renewal": "Hi {0}, your {1} membership ends on {2}. "
               "Renew at the front desk or in the app to keep training without a break.",
}


def twilio_configured() -> bool:
    return bool(settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_whatsapp_from)


def channel(tenant: dict) -> dict:
    """Which provider sends this gym's messages. source: 'own', 'shared', 'twilio' or 'none'."""
    pid, token, source = credentials(tenant)
    if source != "none":
        return {"provider": "meta", "source": source, "pid": pid, "token": token}
    if twilio_configured():
        return {"provider": "twilio", "source": "twilio",
                "sandbox": settings.twilio_whatsapp_from.endswith("+14155238886")}
    return {"provider": "none", "source": "none"}


def send(ch: dict, to10: str, kind: str, params: list[str]) -> tuple[bool, str, str]:
    """Sends a welcome/renewal message (kind) through the gym's channel. Returns (ok, provider_id, detail)."""
    if ch["provider"] == "meta":
        template = settings.wa_template_welcome if kind == "welcome" else settings.wa_template_renewal
        return send_template(ch["pid"], ch["token"], to10, template, params)
    if ch["provider"] == "twilio":
        return send_twilio(to10, kind, params)
    return False, "", "WhatsApp is not connected"


def send_twilio(to10: str, kind: str, params: list[str]) -> tuple[bool, str, str]:
    import json as _json

    content_sid = settings.twilio_content_sid_welcome if kind == "welcome" else settings.twilio_content_sid_renewal
    data = {"From": settings.twilio_whatsapp_from, "To": f"whatsapp:+91{to10}"}
    if content_sid:
        data["ContentSid"] = content_sid
        data["ContentVariables"] = _json.dumps({str(i + 1): str(p)[:200] for i, p in enumerate(params)})
    else:
        data["Body"] = TEXTS[kind].format(*params)
    try:
        r = requests.post(
            TWILIO_API.format(sid=settings.twilio_account_sid),
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            data=data,
            timeout=15,
        )
    except requests.RequestException as e:
        return False, "", f"Could not reach Twilio: {type(e).__name__}"
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.ok:
        return True, body.get("sid", ""), "sent"
    return False, "", f"{body.get('code', r.status_code)}: {body.get('message', '')}"[:300]


def credentials(tenant: dict) -> tuple[str, str, str]:
    """(phone_number_id, token, source) where source is 'own', 'shared' or 'none'."""
    own_id, own_token = tenant.get("wa_phone_number_id") or "", decrypt_text(tenant.get("wa_token_enc"))
    if own_id and own_token:
        return own_id, own_token, "own"
    if settings.whatsapp_phone_number_id and settings.whatsapp_token:
        return settings.whatsapp_phone_number_id, settings.whatsapp_token, "shared"
    return "", "", "none"


def send_template(phone_number_id: str, token: str, to10: str, template: str, params: list[str]) -> tuple[bool, str, str]:
    """Returns (ok, provider_message_id, detail)."""
    body = {
        "messaging_product": "whatsapp",
        "to": f"91{to10}",
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": settings.wa_template_lang},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)[:200]} for p in params]}],
        },
    }
    try:
        r = requests.post(
            f"{GRAPH}/{settings.whatsapp_api_version}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json=body,
            timeout=15,
        )
    except requests.RequestException as e:
        return False, "", f"Could not reach WhatsApp: {type(e).__name__}"
    if r.ok:
        try:
            return True, r.json()["messages"][0]["id"], "sent"
        except (ValueError, KeyError, IndexError):
            return True, "", "sent"
    try:
        err = r.json().get("error", {})
        detail = f"{err.get('code', r.status_code)}: {err.get('error_data', {}).get('details') or err.get('message', '')}"
    except ValueError:
        detail = f"HTTP {r.status_code}"
    return False, "", detail[:300]


def _tenant(db, tenant_id: str) -> dict:
    return dict(db.execute(
        text("""select id, name, code, timezone, wa_welcome, wa_renewal, wa_renewal_days, wa_phone_number_id, wa_token_enc
                from tenants where id = :t"""),
        {"t": tenant_id},
    ).mappings().first())


def _log(db, tenant_id, user_id, kind, ref, status, detail, provider_id="") -> None:
    db.execute(
        text("""insert into notifications (tenant_id, user_id, kind, ref, status, detail, provider_id)
                values (:t, :u, :k, :r, :s, :d, :p) on conflict do nothing"""),
        {"t": tenant_id, "u": user_id, "k": kind, "r": ref, "s": status, "d": detail[:300], "p": provider_id},
    )


def _already_sent(db, user_id: str, kind: str, ref: str) -> bool:
    return db.execute(
        text("select 1 from notifications where user_id = :u and kind = :k and ref = :r and status = 'sent'"),
        {"u": user_id, "k": kind, "r": ref},
    ).first() is not None


def notify_member(db, tenant_id: str, user_id: str, kind: str, ref: str, params: list[str]) -> str:
    """Sends one template message if everything allows it. Returns 'sent', 'failed', 'skipped:<why>' or 'duplicate'."""
    tenant = _tenant(db, tenant_id)
    if not has_feature(db, tenant_id, "whatsapp"):
        return "skipped:not_pro"
    if (kind == "welcome" and not tenant["wa_welcome"]) or (kind == "renewal" and not tenant["wa_renewal"]):
        return "skipped:turned_off"
    member = db.execute(
        text("select phone_enc, whatsapp_opt_in, active from users where id = :u and tenant_id = :t"),
        {"u": user_id, "t": tenant_id},
    ).mappings().first()
    if member is None or not member["active"]:
        return "skipped:inactive"
    if not member["whatsapp_opt_in"]:
        return "skipped:no_opt_in"
    if _already_sent(db, user_id, kind, ref):
        return "duplicate"
    ch = channel(tenant)
    if ch["provider"] == "none":
        _log(db, tenant_id, user_id, kind, ref, "skipped", "WhatsApp is not connected")
        return "skipped:not_connected"
    phone = decrypt_phone(member["phone_enc"])
    if not phone:
        _log(db, tenant_id, user_id, kind, ref, "skipped", "No readable phone number")
        return "skipped:no_phone"
    ok, provider_id, detail = send(ch, phone, kind, params)
    _log(db, tenant_id, user_id, kind, ref, "sent" if ok else "failed", detail, provider_id)
    if not ok:
        log.warning("whatsapp %s to member %s failed: %s", kind, user_id, detail)
    return "sent" if ok else "failed"


def welcome_params(db, tenant_id: str, user_id: str) -> list[str]:
    t = _tenant(db, tenant_id)
    u = db.execute(text("select full_name, member_code from users where id = :u"), {"u": user_id}).mappings().first()
    return [u["full_name"].split()[0], t["name"], u["member_code"] or "", f"{settings.public_app_url}/g/{t['code']}"]


def send_welcome_background(tenant_id: str, user_id: str) -> None:
    """Runs after the response is sent, with its own session, so a slow or failing WhatsApp never delays sign-up."""
    try:
        with SessionLocal() as db:
            notify_member(db, tenant_id, user_id, "welcome", "join", welcome_params(db, tenant_id, user_id))
            db.commit()
    except Exception:  # noqa: BLE001 - must never break sign-up
        log.exception("welcome message failed")


def run_renewal_reminders(db) -> dict:
    """
    For every Pro gym with reminders on: members whose membership (their latest end date) falls within the
    next `wa_renewal_days` days get one reminder for that end date. Safe to run more than once a day.
    """
    summary = {"gyms": 0, "sent": 0, "failed": 0, "skipped": 0}
    gyms = db.execute(text("select id from tenants where active and wa_renewal")).scalars().all()
    for tid in gyms:
        tid = str(tid)
        if not has_feature(db, tid, "whatsapp"):
            continue
        t = _tenant(db, tid)
        today = today_for(t["timezone"])
        due = db.execute(
            text("""
                select u.id, u.full_name, max(s.ends_on) as ends_on
                from users u join subscriptions s on s.user_id = u.id
                where u.tenant_id = :t and u.role = 'member' and u.active and u.whatsapp_opt_in
                  and s.kind = 'membership' and s.status = 'active'
                group by u.id, u.full_name
                having max(s.ends_on) between :lo and :hi
            """),
            {"t": tid, "lo": today, "hi": today + timedelta(days=t["wa_renewal_days"])},
        ).mappings().all()
        summary["gyms"] += 1
        for m in due:
            ref = m["ends_on"].isoformat()
            result = notify_member(db, tid, str(m["id"]), "renewal", ref,
                                   [m["full_name"].split()[0], t["name"], m["ends_on"].strftime("%d %b %Y")])
            key = "sent" if result == "sent" else "failed" if result == "failed" else "skipped"
            summary[key] += 1
            db.commit()
    return summary
