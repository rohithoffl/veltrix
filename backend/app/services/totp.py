"""Time-based one-time codes (RFC 6238, the 6-digit codes of Google Authenticator and similar apps). Standard library only."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6


def new_seed() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(seed: str, counter: int) -> str:
    key = base64.b32decode(seed + "=" * (-len(seed) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITS)
    return f"{number:0{DIGITS}d}"


def verify(seed: str, code: str, last_step: int | None = None, now: float | None = None) -> int | None:
    """
    Returns the time step the code belongs to if it is valid (this step or one either side, to allow clock
    drift), or None. A step at or before `last_step` is refused, so a code cannot be used twice.
    """
    code = (code or "").strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    step_now = int((now if now is not None else time.time()) // STEP_SECONDS)
    for step in (step_now - 1, step_now, step_now + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(_code(seed, step), code):
            return step
    return None


def provisioning_uri(seed: str, account: str, issuer: str = "Veltrix") -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={seed}&issuer={quote(issuer)}"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}")
