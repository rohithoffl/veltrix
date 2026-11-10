"""
Invoices that Veltrix issues to a gym: the maths, the number, the PDF data and the WhatsApp link.

Prices are entered before GST; GST, when it applies, is added on top. Veltrix charges GST only when its own GSTIN is
saved in its business details, so an invoice can never show tax for an unregistered business.
"""
import re
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import text

from ..common import rupees
from ..config import settings
from .invoice_share import api_base
from .pdf import GST_STATES

_ALG = "HS256"
KIND_LABELS = {"trial": "Trial", "subscription": "Subscription", "setup": "Setup", "other": "Services"}


def financial_year(d: date) -> str:
    """Indian financial year: April to March. 2026-11-10 -> '26-27'."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def next_number(db, prefix: str, issued_on: date) -> str:
    """VX/26-27/0001. The counter row is locked by the upsert, so two invoices never get the same number."""
    fy = financial_year(issued_on)
    n = db.execute(text("""
        insert into veltrix_invoice_counters (fy, last_no) values (:fy, 1)
        on conflict (fy) do update set last_no = veltrix_invoice_counters.last_no + 1
        returning last_no"""), {"fy": fy}).scalar()
    return f"{prefix}/{fy}/{n:04d}"


def price_lines(lines: list[dict], gst_rate: Decimal) -> dict:
    """Totals in paise. Tax is rounded once on the whole taxable value, as on a printed tax invoice."""
    out, taxable = [], 0
    for ln in lines:
        amount = ln["qty"] * ln["unit_price_inr"] * 100
        taxable += amount
        out.append({"description": ln["description"].strip(), "sac": ln.get("sac", ""), "qty": ln["qty"],
                    "unit_price_inr": ln["unit_price_inr"], "amount_paise": amount})
    tax = int((Decimal(taxable) * gst_rate / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {"lines": out, "taxable_paise": taxable, "tax_paise": tax, "total_paise": taxable + tax}


def seller_snapshot(biz: dict) -> dict:
    return {k: biz[k] for k in ("name", "address", "phone", "email", "gstin", "upi_id", "bank_details", "terms")}


def pdf_data(inv: dict) -> dict:
    """Shapes a veltrix_invoices row for services.pdf.invoice_pdf."""
    seller = inv["seller"]
    has_tax = bool(seller.get("gstin")) and inv["tax_paise"] > 0
    gstin = inv["bill_to_gstin"]
    pay = []
    if seller.get("upi_id"):
        pay.append(f"UPI: {seller['upi_id']}")
    if seller.get("bank_details"):
        pay.append(seller["bank_details"])
    status = ""
    if inv["status"] == "paid":
        status = f"Paid on {inv['paid_on']:%d %b %Y}." if inv.get("paid_on") else "Paid."
    elif inv["status"] == "void":
        status = "This invoice has been cancelled."
    return {
        **inv,
        "seller": seller,
        "title": "TAX INVOICE" if has_tax else "INVOICE",
        "place_of_supply": (f"{GST_STATES.get(gstin[:2], '')} ({gstin[:2]})" if has_tax and gstin else ""),
        "bill_to_lines": [inv["bill_to_address"], inv["bill_to_phone"], f"GSTIN: {gstin}" if gstin else ""],
        "plan_name": KIND_LABELS.get(inv["kind"], "") if inv["period_from"] and inv["period_to"] else "",
        "no_tax_note": "" if has_tax or seller.get("gstin") else "GST is not charged on this invoice.",
        "extra_blocks": [("How to pay", "\n".join(pay) if inv["status"] == "issued" and inv["total_paise"] > 0 else ""), ("Status", status), ("Notes", inv["notes"]), ("Terms", seller.get("terms", ""))],
        "closing": "Thank you for choosing Veltrix.",
    }


# ---------------------------------------------------------------- sharing on WhatsApp

def make_token(invoice_id: str, version: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"knd": "vxinvoice", "sub": str(invoice_id), "ver": version, "iat": now,
                       "exp": now + timedelta(days=settings.invoice_link_days)}, settings.signing_key, algorithm=_ALG)


def read_token(token: str) -> tuple[str, int]:
    try:
        data = jwt.decode(token, settings.signing_key, algorithms=[_ALG])
        if data.get("knd") != "vxinvoice":
            raise jwt.PyJWTError
        return data["sub"], int(data["ver"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(404, "This invoice link has expired or is not valid. Ask Veltrix to send it again.")


def wa_number(phone: str | None) -> str | None:
    """A saved phone as WhatsApp wants it: digits only, with the country code. A bare 10-digit number is Indian."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return "91" + digits
    if len(digits) == 11 and digits.startswith("0"):
        return "91" + digits[1:]
    return digits if 11 <= len(digits) <= 15 else None


def share(request: Request, inv: dict, to_name: str | None) -> dict:
    url = f"{api_base(request)}/public/veltrix-invoices/{make_token(str(inv['id']), inv['share_token_version'])}.pdf"
    greeting = f"Hi {to_name.split()[0]}," if to_name and to_name.split() else "Hello,"
    pay = f" You can pay by UPI to {inv['seller']['upi_id']}." if inv["seller"].get("upi_id") and inv["total_paise"] > 0 else ""
    message = (f"{greeting} thank you for choosing Veltrix. "
               f"Invoice {inv['number']} for Rs. {rupees(inv['total_paise'])}: {url}{pay}")
    phone = wa_number(inv["bill_to_phone"])
    return {"url": url, "message": message, "whatsapp_url": f"https://wa.me/{phone}?text={quote(message)}" if phone else None,
            "expires_in_days": settings.invoice_link_days}
