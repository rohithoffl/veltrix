"""Thin Razorpay client. Disabled (503) until keys are configured."""
import hashlib
import hmac
import logging

import requests
from fastapi import HTTPException

from ..config import settings

API = "https://api.razorpay.com/v1"
log = logging.getLogger("veltrix.razorpay")


def require_enabled() -> None:
    if not settings.payments_enabled:
        raise HTTPException(503, "Online payments are not switched on yet. Please pay at the front desk.")


def create_order(amount_paise: int, receipt: str, notes: dict) -> dict:
    require_enabled()
    try:
        resp = requests.post(
            f"{API}/orders",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json={"amount": amount_paise, "currency": "INR", "receipt": receipt[:40], "notes": notes},
            timeout=15,
        )
        resp.raise_for_status()
    except requests.RequestException:
        log.exception("razorpay order failed")
        raise HTTPException(502, "Could not start the payment. Please try again.")
    return resp.json()


def refund(payment_id: str, amount_paise: int) -> bool:
    if not settings.payments_enabled:
        return False
    try:
        resp = requests.post(
            f"{API}/payments/{payment_id}/refund",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json={"amount": amount_paise, "speed": "normal"},
            timeout=15,
        )
        resp.raise_for_status()
        return True
    except requests.RequestException:
        log.exception("razorpay refund failed for %s", payment_id)
        return False


def verify_webhook(body: bytes, signature: str) -> bool:
    if not settings.razorpay_webhook_secret:
        return False
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")
