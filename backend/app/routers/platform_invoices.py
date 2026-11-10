"""
Invoices from Veltrix to a gym, made by the Veltrix team: create one when a gym starts a trial or subscribes (with the
setup fee and any other lines), download it as a PDF, send it on WhatsApp, mark it paid or cancel it. Also Veltrix's
own business details, which are printed on every invoice.

Invoices are tax records: they can be cancelled but never edited or deleted, and they outlive the gym.
"""
import json
import logging
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text

from ..common import audit, parse_uuid
from ..db import get_db
from ..security import current_platform_admin
from ..services import veltrix_invoice as vx
from ..services.pdf import invoice_pdf
from .platform import VeltrixPaymentIn, record_gym_payment, today_ist

router = APIRouter(prefix="/platform", tags=["platform"])
public_router = APIRouter(tags=["public"])
Platform = Depends(current_platform_admin)
log = logging.getLogger("veltrix.platform.invoices")

GSTIN = r"^$|^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
BUSINESS_COLUMNS = ("name", "address", "phone", "email", "gstin", "gst_rate", "invoice_prefix", "upi_id", "bank_details", "terms")


class BusinessIn(BaseModel):
    """Veltrix's own details. Fields left out stay as they are."""
    name: str | None = Field(None, min_length=2, max_length=120)
    address: str | None = Field(None, max_length=300)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=160)
    gstin: str | None = Field(None, pattern=GSTIN)
    gst_rate: float | None = Field(None, ge=0, le=28)
    invoice_prefix: str | None = Field(None, pattern=r"^[A-Z0-9]{1,4}$")
    upi_id: str | None = Field(None, max_length=80)
    bank_details: str | None = Field(None, max_length=400)
    terms: str | None = Field(None, max_length=600)


class LineIn(BaseModel):
    description: str = Field(..., min_length=1, max_length=200)
    sac: str = Field("", pattern=r"^[0-9]{0,8}$")
    qty: int = Field(1, ge=1, le=1000)
    unit_price_inr: int = Field(..., ge=0, le=10_000_000)


class InvoiceIn(BaseModel):
    kind: Literal["trial", "subscription", "setup", "other"] = "subscription"
    issued_on: date | None = None
    due_on: date | None = None
    period_from: date | None = None
    period_to: date | None = None
    lines: list[LineIn] = Field(..., min_length=1, max_length=12)
    gst_rate: float | None = Field(None, ge=0, le=28)   # left out: Veltrix's default rate when it has a GSTIN, else none
    igst: bool = False                                  # a customer in another state pays IGST instead of CGST + SGST
    notes: str = Field("", max_length=600)
    # Who is billed. Left out, the gym's own saved name, phone, address and GSTIN are used.
    bill_to_name: str | None = Field(None, min_length=1, max_length=160)
    bill_to_phone: str | None = Field(None, max_length=30)
    bill_to_address: str | None = Field(None, max_length=300)
    bill_to_gstin: str | None = Field(None, pattern=GSTIN)

    @model_validator(mode="after")
    def _dates(self):
        if self.period_to and self.period_from and self.period_to < self.period_from:
            raise ValueError("The period can't end before it starts")
        if self.due_on and self.issued_on and self.due_on < self.issued_on:
            raise ValueError("The due date can't be before the invoice date")
        return self


class MarkPaidIn(BaseModel):
    method: Literal["bank", "upi", "cash", "card", "razorpay", "other"] = "upi"
    reference: str = Field("", max_length=120)
    paid_on: date | None = None
    extend_paid_until: bool = True


class VoidIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v):
        return v.strip()


# ---------------------------------------------------------------- Veltrix's business details

def _business(db) -> dict:
    row = db.execute(text("select * from veltrix_business where id = 1")).mappings().first()
    return {**dict(row), "gst_rate": float(row["gst_rate"])}


@router.get("/business")
def get_business(admin=Platform, db=Depends(get_db)):
    biz = _business(db)
    biz.pop("id", None)
    return biz


@router.put("/business")
def set_business(body: BusinessIn, admin=Platform, db=Depends(get_db)):
    changes = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump(exclude_none=True).items()
               if k in BUSINESS_COLUMNS}
    if not changes:
        raise HTTPException(400, "Nothing to update")
    sets = ", ".join(f"{k} = :{k}" for k in changes)  # keys are filtered against BUSINESS_COLUMNS
    db.execute(text(f"update veltrix_business set {sets}, updated_at = now() where id = 1"), changes)
    audit(db, None, None, "platform.business_updated", "1", {"by": admin.email, "fields": sorted(changes)})
    db.commit()
    return get_business(admin, db)


# ---------------------------------------------------------------- list and read

LIST_SQL = """
    select i.id, i.tenant_id, i.number, i.kind, i.issued_on, i.due_on, i.bill_to_name, i.total_paise, i.status,
           i.paid_on, t.code as gym_code
    from veltrix_invoices i left join tenants t on t.id = i.tenant_id
"""


@router.get("/invoices")
def list_invoices(status: Literal["issued", "paid", "void"] | None = None, admin=Platform, db=Depends(get_db)):
    where, args = ("where i.status = :s", {"s": status}) if status else ("", {})
    rows = db.execute(text(f"{LIST_SQL} {where} order by i.issued_on desc, i.created_at desc limit 300"), args).mappings().all()
    return [dict(r) for r in rows]


@router.get("/gyms/{gym_id}/invoices")
def gym_invoices(gym_id: str, admin=Platform, db=Depends(get_db)):
    rows = db.execute(text(f"{LIST_SQL} where i.tenant_id = :t order by i.issued_on desc, i.created_at desc limit 100"),
                      {"t": parse_uuid(gym_id)}).mappings().all()
    return [dict(r) for r in rows]


def _invoice(db, invoice_id: str) -> dict:
    row = db.execute(text("select * from veltrix_invoices where id = :i"), {"i": parse_uuid(invoice_id)}).mappings().first()
    if row is None:
        raise HTTPException(404, "Invoice not found")
    return dict(row)


def _pdf_response(inv: dict) -> Response:
    pdf = invoice_pdf(vx.pdf_data(inv))
    filename = inv["number"].replace("/", "-") + ".pdf"
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{filename}"', "X-Content-Type-Options": "nosniff"})


@router.get("/invoices/{invoice_id}.pdf")  # declared before the plain route below, which would otherwise catch it
def invoice_file(invoice_id: str, admin=Platform, db=Depends(get_db)):
    return _pdf_response(_invoice(db, invoice_id))


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, admin=Platform, db=Depends(get_db)):
    inv = _invoice(db, invoice_id)
    inv["gst_rate"] = float(inv["gst_rate"])
    return inv


# ---------------------------------------------------------------- create

@router.post("/gyms/{gym_id}/invoices", status_code=201)
def create_invoice(gym_id: str, body: InvoiceIn, request: Request, admin=Platform, db=Depends(get_db)):
    """
    Issues an invoice to a gym. Prices are before GST. GST is added only when Veltrix's GSTIN is saved in its business
    details. The number is the next one in the financial year. Returns the invoice with its WhatsApp link ready.
    """
    gid = parse_uuid(gym_id)
    gym = db.execute(text("select id, name, phone, address, gstin from tenants where id = :t for update"), {"t": gid}).mappings().first()
    if gym is None:
        raise HTTPException(404, "Gym not found")
    biz = _business(db)
    rate = Decimal(str(body.gst_rate if body.gst_rate is not None else (biz["gst_rate"] if biz["gstin"] else 0)))
    if rate > 0 and not biz["gstin"]:
        raise HTTPException(422, "Add Veltrix's GSTIN in the business details before charging GST.")
    if body.igst and rate == 0:
        raise HTTPException(422, "IGST needs a GST rate above zero.")
    issued = body.issued_on or today_ist()
    priced = vx.price_lines([ln.model_dump() for ln in body.lines], rate)
    status, paid_on = ("paid", issued) if priced["total_paise"] == 0 else ("issued", None)  # a free trial has nothing to collect
    number = vx.next_number(db, biz["invoice_prefix"], issued)
    inv_id = db.execute(text("""
        insert into veltrix_invoices (tenant_id, number, kind, issued_on, due_on, period_from, period_to, bill_to_name,
            bill_to_phone, bill_to_address, bill_to_gstin, lines, taxable_paise, gst_rate, igst, tax_paise, total_paise,
            notes, seller, status, paid_on, created_by)
        values (:t, :n, :k, :iss, :due, :pf, :pt, :bn, :bp, :ba, :bg, cast(:lines as jsonb), :tx, :rate, :igst, :tax, :tot,
            :notes, cast(:seller as jsonb), :st, :po, :by) returning id"""),
        {"t": gid, "n": number, "k": body.kind, "iss": issued, "due": body.due_on, "pf": body.period_from,
         "pt": body.period_to, "bn": (body.bill_to_name or gym["name"]).strip(),
         "bp": (body.bill_to_phone if body.bill_to_phone is not None else gym["phone"]).strip(),
         "ba": (body.bill_to_address if body.bill_to_address is not None else gym["address"]).strip(),
         "bg": body.bill_to_gstin if body.bill_to_gstin is not None else gym["gstin"],
         "lines": json.dumps(priced["lines"]), "tx": priced["taxable_paise"], "rate": rate, "igst": body.igst,
         "tax": priced["tax_paise"], "tot": priced["total_paise"], "notes": body.notes.strip(),
         "seller": json.dumps(vx.seller_snapshot(biz)), "st": status, "po": paid_on, "by": admin.email},
    ).scalar()
    audit(db, gid, None, "platform.invoice_created", str(inv_id), {"by": admin.email, "number": number, "total_paise": priced["total_paise"]})
    db.commit()
    return _created(db, request, str(inv_id))


def _owner_name(db, inv: dict) -> str | None:
    """Who the WhatsApp message greets: the gym's owner, if the gym still exists."""
    if inv["tenant_id"] is None:
        return None
    return db.execute(text("select full_name from users where tenant_id = :t and role = 'admin' order by created_at limit 1"),
                      {"t": inv["tenant_id"]}).scalar()


def _created(db, request: Request, invoice_id: str) -> dict:
    inv = _invoice(db, invoice_id)
    return {"id": invoice_id, "number": inv["number"], "total_paise": inv["total_paise"], "status": inv["status"],
            "share": vx.share(request, inv, _owner_name(db, inv))}


# ---------------------------------------------------------------- send, pay, cancel

@router.post("/invoices/{invoice_id}/share")
def share_invoice(invoice_id: str, request: Request, admin=Platform, db=Depends(get_db)):
    """A link to the invoice PDF and a ready-to-send WhatsApp message to the gym's saved number (opens wa.me)."""
    inv = _invoice(db, invoice_id)
    if inv["status"] == "void":
        raise HTTPException(409, "This invoice was cancelled")
    audit(db, inv["tenant_id"], None, "platform.invoice_shared", invoice_id, {"by": admin.email})
    db.commit()
    return vx.share(request, inv, _owner_name(db, inv))


@router.post("/invoices/{invoice_id}/revoke-links")
def revoke_links(invoice_id: str, admin=Platform, db=Depends(get_db)):
    found = db.execute(text("update veltrix_invoices set share_token_version = share_token_version + 1 where id = :i returning id"),
                       {"i": parse_uuid(invoice_id)}).first()
    if found is None:
        raise HTTPException(404, "Invoice not found")
    db.commit()
    return {"ok": True}


@router.post("/invoices/{invoice_id}/mark-paid")
def mark_paid(invoice_id: str, body: MarkPaidIn, admin=Platform, db=Depends(get_db)):
    """Records the gym's payment (same as "Record a payment", so "paid until" moves too) and marks the invoice paid."""
    iid = parse_uuid(invoice_id)
    inv = db.execute(text("select * from veltrix_invoices where id = :i for update"), {"i": iid}).mappings().first()
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv["status"] != "issued":
        raise HTTPException(409, "This invoice is already paid" if inv["status"] == "paid" else "This invoice was cancelled")
    if inv["tenant_id"] is None:
        raise HTTPException(409, "This invoice's gym no longer exists")
    paid_on = body.paid_on or today_ist()
    pay = VeltrixPaymentIn(
        amount_inr=max(1, round(inv["total_paise"] / 100)), paid_on=paid_on, period_from=inv["period_from"],
        period_to=inv["period_to"], method=body.method, reference=body.reference, note=f"Invoice {inv['number']}",
        extend_paid_until=body.extend_paid_until)
    pid = record_gym_payment(db, str(inv["tenant_id"]), pay, admin.email)
    db.execute(text("update veltrix_invoices set status = 'paid', paid_on = :d, payment_id = :p where id = :i"),
               {"d": paid_on, "p": pid, "i": iid})
    audit(db, inv["tenant_id"], None, "platform.invoice_paid", str(iid), {"by": admin.email, "number": inv["number"]})
    db.commit()
    return {"ok": True, "payment_id": pid}


@router.post("/invoices/{invoice_id}/void")
def void_invoice(invoice_id: str, body: VoidIn, admin=Platform, db=Depends(get_db)):
    """Cancels an unpaid invoice and switches off its links. The number stays used, so the series has no gaps."""
    iid = parse_uuid(invoice_id)
    inv = db.execute(text("select number, status, tenant_id from veltrix_invoices where id = :i for update"), {"i": iid}).mappings().first()
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv["status"] == "paid":
        raise HTTPException(409, "A paid invoice can't be cancelled. Issue a credit note with your accountant instead.")
    if inv["status"] == "void":
        raise HTTPException(409, "This invoice is already cancelled")
    db.execute(text("""update veltrix_invoices set status = 'void', void_reason = :r,
                       share_token_version = share_token_version + 1 where id = :i"""), {"r": body.reason, "i": iid})
    audit(db, inv["tenant_id"], None, "platform.invoice_voided", str(iid), {"by": admin.email, "number": inv["number"]})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- the link the gym opens

@public_router.get("/public/veltrix-invoices/{token}.pdf")
def public_invoice(token: str, db=Depends(get_db)):
    invoice_id, version = vx.read_token(token)
    inv = db.execute(text("select * from veltrix_invoices where id = :i"), {"i": invoice_id}).mappings().first()
    if inv is None or inv["share_token_version"] != version or inv["status"] == "void":
        raise HTTPException(404, "This invoice link has expired or is not valid. Ask Veltrix to send it again.")
    return _pdf_response(dict(inv))
