"""
Sharing an invoice on WhatsApp without the WhatsApp API: a signed, expiring link to the PDF and a wa.me
"click to send" link with the message already written. The link works without signing in, so it is long
and signed, expires, and can be switched off for an invoice by bumping its version.
"""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import text

from ..common import rupees
from ..config import settings
from .people import full_phone

_ALG = "HS256"


def make_invoice_token(invoice_id: str, version: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"knd": "invoice", "sub": str(invoice_id), "ver": version, "iat": now,
         "exp": now + timedelta(days=settings.invoice_link_days)},
        settings.signing_key, algorithm=_ALG,
    )


def read_invoice_token(token: str) -> tuple[str, int]:
    try:
        data = jwt.decode(token, settings.signing_key, algorithms=[_ALG])
        if data.get("knd") != "invoice":
            raise jwt.PyJWTError
        return data["sub"], int(data["ver"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(404, "This invoice link has expired or is not valid. Ask the gym to send it again.")


def api_base(request: Request) -> str:
    if settings.public_api_url:
        return settings.public_api_url
    base = str(request.base_url).rstrip("/")
    return base.replace("http://", "https://", 1) if settings.is_production else base


def invoice_share(db, request: Request, tenant_id: str, invoice_id: str) -> dict:
    inv = db.execute(
        text("""
            select i.id, i.number, i.total_paise, i.plan_name, i.period_from, i.period_to, i.share_token_version,
                   u.full_name, u.phone_enc, t.name as gym_name
            from invoices i join users u on u.id = i.user_id join tenants t on t.id = i.tenant_id
            where i.id = :i and i.tenant_id = :t
        """),
        {"i": invoice_id, "t": tenant_id},
    ).mappings().first()
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    token = make_invoice_token(str(inv["id"]), inv["share_token_version"])
    url = f"{api_base(request)}/public/invoices/{token}.pdf"
    first = inv["full_name"].split()[0]
    period = (f" Your {inv['plan_name']} runs from {inv['period_from']:%d %b %Y} to {inv['period_to']:%d %b %Y}."
              if inv["plan_name"] and inv["period_from"] and inv["period_to"] else "")
    message = (f"Hi {first}, welcome to {inv['gym_name']}!{period} "
              f"Invoice {inv['number']} for Rs. {rupees(inv['total_paise'])}: {url}")
    phone = full_phone(inv["phone_enc"])
    return {"url": url, "message": message,
            "whatsapp_url": f"https://wa.me/91{phone}?text={quote(message)}" if phone else None,
            "expires_in_days": settings.invoice_link_days}
