import json
import logging
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, parse_uuid, require_user, today_for
from ..db import get_db
from ..security import AdminUser, AnyUser, MemberUser, User
from ..services import razorpay
from ..services.billing import (
    ADD_ON_KINDS, add_subscription, charge_for, get_plan, issue_invoice, membership_status, record_offline_payment,
    require_base_membership, tenant_tax,
)
from ..services.offers import bonus_text, quote
from ..services.store import price_items
from ..services.invoice_share import invoice_share, read_invoice_token
from ..services.pdf import invoice_pdf
from ..tiers import require_any_shop, require_feature
from .gym import plans_with_offers

router = APIRouter(tags=["billing"])
public_router = APIRouter(tags=["public"])
log =logging.getLogger("veltrix.billing")


class OfflinePaymentIn(BaseModel):
    member_id: str
    plan_id: str
    method: Literal["cash", "upi", "card", "bank"]
    amount_inr: int | None = Field(None, ge=0, le=1_000_000)
    reference: str = Field("", max_length=120)
    starts_on: date | None = None
    offer_id: str | None = None


class StoreLineIn(BaseModel):
    item_id: str = Field(..., max_length=64)
    qty: int = Field(..., ge=1, le=50)


class StoreSaleIn(BaseModel):
    member_id: str | None = None
    customer_name: str = Field("", max_length=60)
    items: list[StoreLineIn] = Field(..., min_length=1, max_length=30)
    method: Literal["cash", "upi", "card", "bank"]
    reference: str = Field("", max_length=120)


class CheckoutIn(BaseModel):
    plan_id: str
    offer_id: str | None = None


@router.post("/billing/payments", status_code=201)
def record_payment(body: OfflinePaymentIn, user: User = AdminUser, db=Depends(get_db)):
    mid = parse_uuid(body.member_id)
    require_user(db, user.tenant_id, mid, "member")
    plan = get_plan(db, user.tenant_id, parse_uuid(body.plan_id))
    result = record_offline_payment(
        db, tenant_id=user.tenant_id, member_id=mid, plan=plan, method=body.method, amount_inr=body.amount_inr,
        reference=body.reference, starts_on=body.starts_on, recorded_by=user.id,
        offer_id=parse_uuid(body.offer_id) if body.offer_id else None,
    )
    audit(db, user.tenant_id, user.id, "payment.recorded", result["payment_id"],
          {"member": mid, "plan": plan["name"], "amount_paise": result["amount_paise"], "method": body.method,
           "offer": body.offer_id})
    db.commit()
    return result


@router.post("/billing/store-sale", status_code=201, dependencies=[Depends(require_any_shop())])
def record_store_sale(body: StoreSaleIn, user: User = AdminUser, db=Depends(get_db)):
    """
    A store purchase paid at the desk (cash, UPI, card). Prices and stock come from the database; stock
    goes down straight away. The buyer can be a member or a walk-in. Store sales get a receipt, not a GST
    invoice, the same as online store orders.
    """
    mid = None
    if body.member_id:
        mid = parse_uuid(body.member_id)
        require_user(db, user.tenant_id, mid, "member")
    wanted: dict[str, int] = {}
    for line in body.items:
        iid = parse_uuid(line.item_id)
        wanted[iid] = wanted.get(iid, 0) + line.qty
    total, lines = price_items(db, user.tenant_id, wanted, take_stock=True)
    desc = "Store: " + ", ".join(f"{x['qty']} x {x['name']}" for x in lines)
    if mid is None and body.customer_name.strip():
        desc += f" (walk-in: {body.customer_name.strip()})"
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, items, description,
                                  reference, recorded_by, paid_at)
            values (:t, :u, 'fridge', :m, 'paid', :a, cast(:items as jsonb), :d, :r, :by, now()) returning id
        """),
        {"t": user.tenant_id, "u": mid, "m": body.method, "a": total * 100, "items": json.dumps(lines),
         "d": desc[:300], "r": body.reference.strip(), "by": user.id},
    ).scalar()
    audit(db, user.tenant_id, user.id, "store.sale_recorded", str(pay_id), {"amount_paise": total * 100, "method": body.method})
    db.commit()
    return {"payment_id": str(pay_id), "amount_paise": total * 100, "description": desc, "items": lines}


@router.get("/billing/payments")
def list_payments(
    date_from: date | None = None,
    date_to: date | None = None,
    method: str | None = Query(None, pattern="^(cash|upi|card|bank|razorpay)$"),
    purpose: str | None = Query(None, pattern="^(membership|pt|activity|fridge|other)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    user: User = AdminUser,
    db=Depends(get_db),
):
    today = today_for(user.timezone)
    params = {
        "t": user.tenant_id,
        "f": date_from or today.replace(day=1),
        "to": (date_to or today) + timedelta(days=1),
        "tz": user.timezone,
    }
    where = ["p.tenant_id = :t", "p.paid_at is not null",
             "(p.paid_at at time zone :tz) >= :f", "(p.paid_at at time zone :tz) < :to"]
    if method:
        where.append("p.method = :m")
        params["m"] = method
    if purpose:
        where.append("p.purpose = :pu")
        params["pu"] = purpose
    clause = " and ".join(where)
    summary = db.execute(
        text(f"""
            select count(*) as count,
                   coalesce(sum(p.amount_paise) filter (where p.status = 'paid'), 0) as total_paise,
                   coalesce(sum(p.amount_paise) filter (where p.status = 'refunded'), 0) as refunded_paise
            from payments p where {clause}
        """),
        params,
    ).mappings().first()
    rows = db.execute(
        text(f"""
            select p.id, p.paid_at, p.purpose, p.method, p.status, p.amount_paise, p.description, p.reference,
                   coalesce(u.full_name, 'Walk-in') as full_name, u.member_code, i.id as invoice_id,
                   i.number as invoice_number
            from payments p left join users u on u.id = p.user_id
            left join invoices i on i.payment_id = p.id
            where {clause}
            order by p.paid_at desc limit :lim offset :off
        """),
        {**params, "lim": page_size, "off": (page - 1) * page_size},
    ).mappings().all()
    return {**dict(summary), "items": [dict(r) for r in rows]}


@router.post("/billing/subscriptions/{sub_id}/cancel")
def cancel_subscription(sub_id: str, user: User = AdminUser, db=Depends(get_db)):
    sid = parse_uuid(sub_id)
    found = db.execute(
        text("update subscriptions set status = 'cancelled' where id = :s and tenant_id = :t and status = 'active' returning id"),
        {"s": sid, "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Active subscription not found")
    audit(db, user.tenant_id, user.id, "subscription.cancelled", sid)
    db.commit()
    return {"ok": True}


@router.get("/billing/invoices/{invoice_id}.pdf")
def get_invoice_pdf(invoice_id: str, user: User = AnyUser, db=Depends(get_db)):
    iid = parse_uuid(invoice_id)
    inv = db.execute(
        text("select * from invoices where id = :i and tenant_id = :t"), {"i": iid, "t": user.tenant_id}
    ).mappings().first()
    if inv is None or (user.role == "member" and str(inv["user_id"]) != user.id) or user.role == "trainer":
        raise HTTPException(404, "Invoice not found")
    return _pdf_response(db, dict(inv))


def _pdf_response(db, inv: dict) -> Response:
    logo = db.execute(text("select png from gym_logos where tenant_id = :t"), {"t": inv["tenant_id"]}).scalar()
    pdf = invoice_pdf(inv, bytes(logo) if logo else None)
    filename = inv["number"].replace("/", "-") + ".pdf"
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{filename}"', "X-Content-Type-Options": "nosniff"})


@router.post("/billing/invoices/{invoice_id}/share")
def share_invoice(invoice_id: str, request: Request, user: User = AdminUser, db=Depends(get_db)):
    """A link to the invoice PDF and a ready-to-send WhatsApp message (opens wa.me; the owner taps send)."""
    out = invoice_share(db, request, user.tenant_id, parse_uuid(invoice_id))
    audit(db, user.tenant_id, user.id, "invoice.shared", invoice_id)
    db.commit()
    return out


@router.post("/billing/invoices/{invoice_id}/revoke-links")
def revoke_invoice_links(invoice_id: str, user: User = AdminUser, db=Depends(get_db)):
    """Switches off every link already sent for this invoice."""
    found = db.execute(
        text("update invoices set share_token_version = share_token_version + 1 where id = :i and tenant_id = :t returning id"),
        {"i": parse_uuid(invoice_id), "t": user.tenant_id},
    ).first()
    if found is None:
        raise HTTPException(404, "Invoice not found")
    audit(db, user.tenant_id, user.id, "invoice.links_revoked", invoice_id)
    db.commit()
    return {"ok": True}


@public_router.get("/public/invoices/{token}.pdf")
def public_invoice(token: str, db=Depends(get_db)):
    invoice_id, version = read_invoice_token(token)
    inv = db.execute(text("select * from invoices where id = :i"), {"i": invoice_id}).mappings().first()
    if inv is None or inv["share_token_version"] != version:
        raise HTTPException(404, "This invoice link has expired or is not valid. Ask the gym to send it again.")
    return _pdf_response(db, dict(inv))


# ---------------------------------------------------------------- member side

@router.get("/billing/me")
def my_billing(user: User = MemberUser, db=Depends(get_db)):
    today = today_for(user.timezone)
    pays = db.execute(
        text("""
            select p.id, p.purpose, p.method, p.status, p.amount_paise, p.description, p.paid_at,
                   i.id as invoice_id, i.number as invoice_number
            from payments p left join invoices i on i.payment_id = p.id
            where p.user_id = :u and p.status <> 'created'
            order by p.created_at desc limit 50
        """),
        {"u": user.id},
    ).mappings().all()
    tax = tenant_tax(db, user.tenant_id)
    return {
        "status": membership_status(db, user.id, today),
        "payments": [dict(p) for p in pays],
        "plans": [{**p, "charge_paise": charge_for(p["price_inr"], tax, p)["total"]}
                  for p in plans_with_offers(db, user.tenant_id, today)],
    }


@router.post("/billing/checkout")
def checkout_plan(body: CheckoutIn, user: User = MemberUser, db=Depends(get_db)):
    razorpay.require_enabled()
    plan = get_plan(db, user.tenant_id, parse_uuid(body.plan_id))
    q = quote(db, user.tenant_id, plan, parse_uuid(body.offer_id) if body.offer_id else None, today_for(user.timezone))
    charge = charge_for(q["price_inr"], tenant_tax(db, user.tenant_id), plan)
    if plan["kind"] in ADD_ON_KINDS:
        require_base_membership(db, user.id, today_for(user.timezone))
    if charge["total"] < 100:
        raise HTTPException(409, "This plan is free with the offer. Ask the front desk to add it for you.")
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, amount_paise, plan_id, description,
                                  offer_id, list_price_inr, bonus_months, bonus_days, gst_rate)
            values (:t, :u, :pu, 'razorpay', :a, :pl, :d, :o, :lp, :bm, :bd, :gr) returning id
        """),
        {"t": user.tenant_id, "u": user.id, "pu": plan["kind"], "a": charge["total"], "pl": plan["id"],
         "d": q["description"], "o": q["offer_id"], "lp": q["list_price_inr"], "bm": q["bonus_months"], "bd": q["bonus_days"],
         "gr": charge["rate"]},
    ).scalar()
    order = razorpay.create_order(charge["total"], str(pay_id), {"tenant_id": user.tenant_id, "payment_id": str(pay_id)})
    db.execute(text("update payments set razorpay_order_id = :o where id = :p"), {"o": order["id"], "p": pay_id})
    db.commit()
    return {"key_id": razorpay.settings.razorpay_key_id, "order_id": order["id"], "amount": charge["total"],
            "currency": "INR", "description": plan["name"]}


# ---------------------------------------------------------------- Razorpay webhook

@router.post("/payments/webhook")
async def razorpay_webhook(request: Request, db=Depends(get_db)):
    """
    The only place online payments are confirmed, so a closed browser tab can't skip it.
    Safe against duplicate deliveries: the payment row is locked and processed once.
    """
    body = await request.body()
    if not razorpay.verify_webhook(body, request.headers.get("x-razorpay-signature", "")):
        raise HTTPException(400, "Invalid signature")
    event = json.loads(body)
    if event.get("event") != "payment.captured":
        return {"status": "ignored"}
    entity = event["payload"]["payment"]["entity"]

    pay = db.execute(
        text("select * from payments where razorpay_order_id = :o for update"), {"o": entity["order_id"]}
    ).mappings().first()
    if pay is None:
        log.warning("webhook for unknown order %s", entity.get("order_id"))
        return {"status": "unknown_order"}
    if pay["status"] != "created":
        return {"status": "already_processed"}

    if entity["amount"] != pay["amount_paise"]:
        status = "amount_mismatch"
    elif pay["purpose"] == "fridge":
        status = _fulfil_fridge(db, pay)
    else:
        status = "paid"

    db.execute(
        text("update payments set status = :s, razorpay_payment_id = :rp, paid_at = now() where id = :id"),
        {"s": status, "rp": entity["id"], "id": pay["id"]},
    )
    if status == "paid" and pay["purpose"] in ("membership", "pt", "activity"):
        tz = db.execute(text("select timezone from tenants where id = :t"), {"t": pay["tenant_id"]}).scalar()
        plan = get_plan(db, str(pay["tenant_id"]), str(pay["plan_id"]), active_only=False)
        # Use what was sold at checkout, even if the plan or offer changed since.
        sold = {
            "bonus_months": pay["bonus_months"], "bonus_days": pay["bonus_days"], "offer_id": pay["offer_id"],
            "bonus_label": bonus_text(pay["bonus_months"], pay["bonus_days"]),
        }
        add_subscription(db, str(pay["tenant_id"]), str(pay["user_id"]), plan, str(pay["id"]),
                         round(pay["amount_paise"] / 100), None, today_for(tz), sold)
        issue_invoice(db, str(pay["tenant_id"]), str(pay["id"]))
    db.commit()

    if status == "paid_stock_issue":
        # Money was taken but the items are gone: refund automatically, then record the outcome.
        refunded = razorpay.refund(entity["id"], pay["amount_paise"])
        db.execute(text("update payments set status = :s where id = :id"),
                   {"s": "refunded" if refunded else "refund_failed", "id": pay["id"]})
        db.commit()
        status = "refunded" if refunded else "refund_failed"
    return {"status": status}


def _fulfil_fridge(db, pay) -> str:
    """Reduce stock for every line inside a savepoint. If any line is short, undo all of them."""
    sp = db.begin_nested()
    for line in pay["items"] or []:
        ok = db.execute(
            text("""
                update inventory_items set stock = stock - :q
                where id = :i and tenant_id = :t and stock >= :q returning id
            """),
            {"q": line["qty"], "i": line["item_id"], "t": pay["tenant_id"]},
        ).first()
        if ok is None:
            sp.rollback()  # keeps the outer transaction and the lock on the payment row
            return "paid_stock_issue"
    sp.commit()
    return "paid"
