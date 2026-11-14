"""Owner's WhatsApp settings and log, and the daily job that sends renewal reminders."""
import hmac
import logging
import time

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, normalise_phone, today_for
from ..config import settings
from ..crypto import encrypt_text
from ..db import get_db
from ..security import AdminUser, User
from ..services.coaching import run_plan_refresh
from ..services.leads import purge_stale
from ..services.monitoring import record_uptime
from ..services.whatsapp import _tenant, channel, run_renewal_reminders, send
from ..tiers import has_feature

router = APIRouter(tags=["whatsapp"])
log = logging.getLogger("veltrix.jobs")


class WhatsAppSettingsIn(BaseModel):
    wa_welcome: bool
    wa_renewal: bool
    wa_renewal_days: int = Field(7, ge=1, le=30)
    # The gym's own WhatsApp Business number (optional). Send token "" to keep the saved one.
    wa_phone_number_id: str = Field("", max_length=40, pattern=r"^\d*$")
    wa_token: str = Field("", max_length=600)
    use_shared_number: bool = False


class TestIn(BaseModel):
    phone: str = Field(..., max_length=20)


@router.get("/gym/whatsapp")
def whatsapp_status(user: User = AdminUser, db=Depends(get_db)):
    t = _tenant(db, user.tenant_id)
    ch = channel(t)
    source = ch["source"]
    sent_30d = db.execute(
        text("""select count(*) filter (where status = 'sent'), count(*) filter (where status = 'failed')
                from notifications where tenant_id = :t and created_at > now() - interval '30 days'"""),
        {"t": user.tenant_id},
    ).first()
    opted = db.execute(
        text("select count(*) filter (where whatsapp_opt_in), count(*) from users where tenant_id = :t and role = 'member' and active"),
        {"t": user.tenant_id},
    ).first()
    return {
        "pro": has_feature(db, user.tenant_id, "whatsapp"),
        "source": source,
        "provider": ch["provider"],
        "sandbox": bool(ch.get("sandbox")),
        "sandbox_join": settings.twilio_sandbox_join if ch.get("sandbox") else "",
        "sandbox_number": "+1 415 523 8886" if ch.get("sandbox") else "",
        "own_number_saved": bool(t["wa_phone_number_id"] and t["wa_token_enc"]),
        "wa_phone_number_id": t["wa_phone_number_id"],
        "wa_welcome": t["wa_welcome"], "wa_renewal": t["wa_renewal"], "wa_renewal_days": t["wa_renewal_days"],
        "templates": {"welcome": settings.wa_template_welcome, "renewal": settings.wa_template_renewal, "language": settings.wa_template_lang},
        "sent_30d": sent_30d[0], "failed_30d": sent_30d[1],
        "members_opted_in": opted[0], "members_total": opted[1],
    }


@router.put("/gym/whatsapp")
def save_whatsapp(body: WhatsAppSettingsIn, user: User = AdminUser, db=Depends(get_db)):
    sets = {"wa_welcome": body.wa_welcome, "wa_renewal": body.wa_renewal, "wa_renewal_days": body.wa_renewal_days}
    if body.use_shared_number:
        sets.update(wa_phone_number_id="", wa_token_enc="")
    elif body.wa_phone_number_id:
        sets["wa_phone_number_id"] = body.wa_phone_number_id
        if body.wa_token.strip():
            sets["wa_token_enc"] = encrypt_text(body.wa_token.strip())
    cols = ", ".join(f"{k} = :{k}" for k in sets)  # keys are fixed above, never from the request
    db.execute(text(f"update tenants set {cols} where id = :t"), {**sets, "t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "whatsapp.settings_updated", details={k: v for k, v in sets.items() if k != "wa_token_enc"})
    db.commit()
    return {"ok": True}


@router.post("/gym/whatsapp/test")
def whatsapp_test(body: TestIn, user: User = AdminUser, db=Depends(get_db)):
    """Sends the welcome template to any number, to check the connection and the template."""
    if not has_feature(db, user.tenant_id, "whatsapp"):
        raise HTTPException(402, "Automatic WhatsApp messages are part of Veltrix Pro")
    phone = normalise_phone(body.phone)
    t = _tenant(db, user.tenant_id)
    ch = channel(t)
    if ch["provider"] == "none":
        raise HTTPException(409, "WhatsApp isn't connected yet. Ask the Veltrix team to connect it.")
    ok, provider_id, detail = send(ch, phone, "welcome",
                                   [user.full_name.split()[0], t["name"], "TEST", f"{settings.public_app_url}/g/{t['code']}"])
    db.execute(
        text("""insert into notifications (tenant_id, user_id, kind, ref, status, detail, provider_id)
                values (:t, null, 'test', :r, :s, :d, :p)"""),
        {"t": user.tenant_id, "r": f"••••{phone[-4:]}", "s": "sent" if ok else "failed", "d": detail, "p": provider_id},
    )
    db.commit()
    if not ok:
        raise HTTPException(502, f"WhatsApp refused the message. {explain(detail)}")
    return {"ok": True, "sent_from": ch["source"]}


def explain(detail: str) -> str:
    """Turns Meta's common error codes into a next step."""
    hints = {
        "131030": "This number isn't on the allowed list of the Meta test number. Add it under API Setup > To.",
        "132001": "The template name or language doesn't exist or isn't approved yet. Check WhatsApp Manager > Message templates.",
        "132000": "The template's number of variables doesn't match. It needs exactly the variables listed in DEPLOY.md.",
        "190": "The access token has expired or is wrong. Create a permanent System User token.",
        "131047": "More than 24 hours since the member last messaged; only approved templates can be sent.",
        "100": "The phone number ID is wrong.",
        # Twilio
        "63015": "This phone hasn't joined the Twilio Sandbox. From that phone, send the join message to +1 415 523 8886 on WhatsApp (it lasts 3 days).",
        "63016": "More than 24 hours since this phone last messaged the Twilio number. Send the join message again, or set up approved Twilio templates.",
        "20003": "The Twilio Account SID or Auth Token is wrong.",
        "21211": "That phone number isn't valid.",
        "63007": "TWILIO_WHATSAPP_FROM isn't a WhatsApp number on this Twilio account.",
        "21608": "Twilio trial accounts can only message verified numbers. Verify it in Twilio, or upgrade the account.",
    }
    code = detail.split(":")[0].strip()
    return hints.get(code, f"Details: {detail}")


@router.get("/gym/whatsapp/log")
def whatsapp_log(user: User = AdminUser, db=Depends(get_db)):
    rows = db.execute(
        text("""
            select n.id, n.kind, n.ref, n.status, n.detail, n.created_at, u.full_name, u.member_code
            from notifications n left join users u on u.id = n.user_id
            where n.tenant_id = :t order by n.created_at desc limit 100
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return [{**dict(r), "hint": explain(r["detail"]) if r["status"] == "failed" else ""} for r in rows]


@router.post("/jobs/daily")
def daily_job(x_job_secret: str = Header(""), db=Depends(get_db)):
    """Called once a day by the GitHub Actions schedule. Protected by JOBS_SECRET."""
    if not settings.jobs_secret or not hmac.compare_digest(x_job_secret, settings.jobs_secret):
        raise HTTPException(403, "Forbidden")
    summary = run_renewal_reminders(db)
    summary.update(run_plan_refresh(db, today_for))
    summary["leads_purged"] = purge_stale(db)
    db.commit()
    log.info("daily job: %s", summary)
    return summary


@router.post("/jobs/heartbeat")
def heartbeat(x_job_secret: str = Header(""), db=Depends(get_db)):
    """
    Called by the 10-minute keep-alive pinger. Records that the API and database answered, and how fast.
    A gap in these records is how downtime is measured (see the platform console).
    """
    if not settings.jobs_secret or not hmac.compare_digest(x_job_secret, settings.jobs_secret):
        raise HTTPException(403, "Forbidden")
    started = time.perf_counter()
    db.execute(text("select 1"))
    record_uptime(db, True, round((time.perf_counter() - started) * 1000))
    return {"status": "ok"}
