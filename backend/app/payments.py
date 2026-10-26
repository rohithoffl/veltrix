import json
import uuid

import requests
from fastapi import HTTPException
from sqlalchemy import text

from .config import settings

RAZORPAY_API = "https://api.razorpay.com/v1"


def start_checkout(db, tenant_id: str, user_id: str, purpose: str, amount_inr: int, items: list[dict]) -> dict:
    """
    Creates a pending order in our database and a matching Razorpay order.
    The amount is computed on the server. The browser never sends a price.
    """
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(503, "Payments are not configured yet.")

    order_id = uuid.uuid4()
    amount_paise = amount_inr * 100

    db.execute(
        text("""
            insert into orders (id, tenant_id, user_id, purpose, amount_paise, items)
            values (:id, :t, :u, :p, :a, cast(:items as jsonb))
        """),
        {
            "id": order_id,
            "t": tenant_id,
            "u": user_id,
            "p": purpose,
            "a": amount_paise,
            "items": json.dumps(items),
        },
    )

    try:
        resp = requests.post(
            f"{RAZORPAY_API}/orders",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": str(order_id),
                "notes": {"tenant_id": str(tenant_id), "order_id": str(order_id), "purpose": purpose},
            },
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException:
        db.rollback()
        raise HTTPException(502, "Could not start the payment. Please try again.")

    rzp = resp.json()
    db.execute(
        text("update orders set razorpay_order_id = :r where id = :id"),
        {"r": rzp["id"], "id": order_id},
    )
    db.commit()

    return {
        "key_id": settings.razorpay_key_id,
        "order_id": rzp["id"],
        "amount": amount_paise,
        "currency": "INR",
        "purpose": purpose,
    }
