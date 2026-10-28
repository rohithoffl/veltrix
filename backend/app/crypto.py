"""
Phone numbers are never stored in plain text.
- phone_hash: keyed HMAC, used to find the account at login (cannot be reversed).
- phone_enc: Fernet-encrypted copy, decrypted only for the gym owner (renewal reminders).
Both keys derive from DATA_SECRET, so a database leak alone does not expose numbers.
"""
import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken

from .config import settings

_hmac_key = hashlib.sha256(b"veltrix-phone-hmac|" + settings.data_secret.encode()).digest()
_fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"veltrix-phone-enc|" + settings.data_secret.encode()).digest()))


def phone_hash(tenant_id: str, phone10: str) -> str:
    return hmac.new(_hmac_key, f"{tenant_id}|{phone10}".encode(), hashlib.sha256).hexdigest()


def encrypt_phone(phone10: str) -> str:
    return _fernet.encrypt(phone10.encode()).decode()


def decrypt_phone(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet.decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def encrypt_text(value: str) -> str:
    return _fernet.encrypt(value.encode()).decode() if value else ""


def decrypt_text(token: str | None) -> str:
    if not token:
        return ""
    try:
        return _fernet.decrypt(token.encode()).decode()
    except InvalidToken:
        return ""
