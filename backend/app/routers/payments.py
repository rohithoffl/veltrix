import hashlib
import hmac
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text

from ..common import grant_membership
from ..config import settings
from ..db import get_db

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/webhook")
async def razorpay_webhook(request: Request, db=Depends(get_db)):
    """
    Razorpay calls this after a payment. This is the only place where stock is reduced
    and memberships are extended, so a closed browser tab cannot skip it.
    """
    if not settings.razorpay_webhook_secret:
        raise HTTPException(503, "Webhook secret is not configured")

    body = await request.body()
    signature = request.headers.get("x-razorpay-signature", "")
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(400, "Invalid signature")

    event = json.loads(body)
    if event.get("event") != "payment.captured":
        return {"status": "ignored"}

    payment = event["payload"]["payment"]["entity"]

    # Lock the order row so two deliveries of the same webhook cannot both process it.
    order = db.execute(
        text("select * from orders where razorpay_order_id = :r for update"),
        {"r": payment["order_id"]},
    ).mappings().first()

    if order is None:
        return {"status": "unknown_order"}
    if order["status"] != "created":
        return {"status": "already_processed"}

    if payment["amount"] != order["amount_paise"]:
        db.execute(
            text("update orders set status = 'amount_mismatch', payment_id = :p where id = :id"),
            {"p": payment["id"], "id": order["id"]},
        )
        db.commit()
        return {"status": "amount_mismatch"}

    if order["purpose"] == "membership":
        grant_membership(db, order["tenant_id"], order["user_id"], settings.membership_days)
        status = "paid"
    else:
        status = fulfil_fridge_order(db, order)

    db.execute(
        text("update orders set status = :s, payment_id = :p, paid_at = now() where id = :id"),
        {"s": status, "p": payment["id"], "id": order["id"]},
    )
    db.commit()
    return {"status": status}


def fulfil_fridge_order(db, order) -> str:
    """
    Reduce stock for every line. If any line no longer has enough stock, roll back
    all reductions and flag the order for an admin. The money has already been taken,
    so the order is never silently dropped.
    """
    for line in order["items"] or []:
        reduced = db.execute(
            text("""
                update inventory_items
                set stock = stock - :q
                where id = :i and tenant_id = :t and stock >= :q
                returning id
            """),
            {"q": line["qty"], "i": line["item_id"], "t": order["tenant_id"]},
        ).first()
        if reduced is None:
            db.rollback()  # undo any reductions made so far in this transaction
            return "paid_stock_issue"
    return "paid"
