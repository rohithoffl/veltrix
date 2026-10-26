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
    add_subscription, charge_for, get_plan, issue_invoice, membership_status, record_offline_payment, tenant_tax,
)
from ..services.pdf import invoice_pdf

router = APIRouter(tags=["billing"])
log = logging.getLogger("veltrix.billing")


class OfflinePaymentIn(BaseModel):
    member_id: str
    plan_id: str
    method: Literal["cash", "upi", "card", "bank"]
    amount_inr: int | None = Field(None, ge=0, le=1_000_000)
    reference: str = Field("", max_length=120)
    starts_on: date | None = None


class CheckoutIn(BaseModel):
    plan_id: str


@router.post("/billing/payments", status_code=201)
def record_payment(body: OfflinePaymentIn, user: User = AdminUser, db=Depends(get_db)):
    mid = parse_uuid(body.member_id)
    require_user(db, user.tenant_id, mid, "member")
    plan = get_plan(db, user.tenant_id, parse_uuid(body.plan_id))
    amount = plan["price_inr"] if body.amount_inr is None else body.amount_inr
    result = record_offline_payment(
        db, tenant_id=user.tenant_id, member_id=mid, plan=plan, method=body.method, amount_inr=amount,
        reference=body.reference, starts_on=body.starts_on, recorded_by=user.id,
    )
    audit(db, user.tenant_id, user.id, "payment.recorded", result["payment_id"],
          {"member": mid, "plan": plan["name"], "amount_inr": amount, "method": body.method})
    db.commit()
    return result


@router.get("/billing/payments")
def list_payments(
    date_from: date | None = None,
    date_to: date | None = None,
    method: str | None = Query(None, pattern="^(cash|upi|card|bank|razorpay)$"),
    purpose: str | None = Query(None, pattern="^(membership|pt|fridge|other)$"),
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
                   u.full_name, u.member_code, i.id as invoice_id, i.number as invoice_number
            from payments p join users u on u.id = p.user_id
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
    pdf = invoice_pdf(dict(inv))
    filename = inv["number"].replace("/", "-") + ".pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{filename}"'})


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
    plans = db.execute(
        text("""
            select id, name, kind, duration_days, price_inr from membership_plans
            where tenant_id = :t and active order by kind, sort, duration_days
        """),
        {"t": user.tenant_id},
    ).mappings().all()
    return {
        "status": membership_status(db, user.id, today),
        "payments": [dict(p) for p in pays],
        "plans": [{**dict(p), "charge_paise": charge_for(p["price_inr"], tax)["total"]} for p in plans],
    }


@router.post("/billing/checkout")
def checkout_plan(body: CheckoutIn, user: User = MemberUser, db=Depends(get_db)):
    razorpay.require_enabled()
    plan = get_plan(db, user.tenant_id, parse_uuid(body.plan_id))
    charge = charge_for(plan["price_inr"], tenant_tax(db, user.tenant_id))
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, amount_paise, plan_id, description)
            values (:t, :u, :pu, 'razorpay', :a, :pl, :d) returning id
        """),
        {"t": user.tenant_id, "u": user.id, "pu": plan["kind"], "a": charge["total"], "pl": plan["id"],
         "d": f"{plan['name']} ({plan['duration_days']} days)"},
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
    if status == "paid" and pay["purpose"] in ("membership", "pt"):
        tz = db.execute(text("select timezone from tenants where id = :t"), {"t": pay["tenant_id"]}).scalar()
        plan = get_plan(db, str(pay["tenant_id"]), str(pay["plan_id"]), active_only=False)
        add_subscription(db, str(pay["tenant_id"]), str(pay["user_id"]), plan, str(pay["id"]),
                         plan["price_inr"], None, today_for(tz))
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
