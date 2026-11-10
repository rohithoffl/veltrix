"""Creating accounts and reading contact details."""
import re

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from ..crypto import decrypt_phone, encrypt_phone, phone_hash
from ..security import hash_secret

PIN_RE = re.compile(r"^\d{4,6}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_pin(pin: str) -> str:
    if not PIN_RE.match(pin or ""):
        raise HTTPException(422, "PIN must be 4 to 6 digits")
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        raise HTTPException(422, "That PIN is too easy to guess. Avoid repeated or sequential digits.")
    return pin


def validate_password(password: str) -> str:
    if len(password or "") < 8:
        raise HTTPException(422, "Password must be at least 8 characters")
    if len(password.encode()) > 72:
        raise HTTPException(422, "Password must be 72 bytes or fewer")
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise HTTPException(422, "Use both letters and numbers in the password")
    if password.lower() in COMMON_PASSWORDS or len(set(password)) < 4:
        raise HTTPException(422, "That password is too common. Pick something only you would think of.")
    return password


# The passwords attackers try first. Not a complete list, just the worst offenders.
COMMON_PASSWORDS = {
    "password1", "password12", "password123", "passw0rd", "qwerty123", "qwerty1234", "abc12345", "abcd1234",
    "iloveyou1", "welcome1", "welcome123", "admin123", "admin1234", "letmein123", "gym12345", "gym123456",
    "12345678a", "123456789a", "a1234567", "a12345678", "india123", "india1234", "test1234", "changeme1",
}


def next_member_code(db, tenant_id: str) -> str:
    n = db.execute(
        text("update tenants set next_member_no = next_member_no + 1 where id = :t returning next_member_no - 1"),
        {"t": tenant_id},
    ).scalar()
    return f"C{n:03d}"


def create_person(
    db,
    tenant_id: str,
    *,
    role: str,
    full_name: str,
    email: str | None = None,
    phone10: str | None = None,
    secret: str,
    consent: bool = False,
    joined_on=None,
    whatsapp_opt_in: bool = False,
) -> dict:
    """Members sign in with phone + PIN. Staff sign in with email + password."""
    if role == "member":
        if not phone10:
            raise HTTPException(422, "A mobile number is required for members")
        validate_pin(secret)
        kind = "pin"
    else:
        if not email or not EMAIL_RE.match(email):
            raise HTTPException(422, "A valid email is required for staff")
        validate_password(secret)
        kind = "password"

    member_code = next_member_code(db, tenant_id) if role == "member" else None
    try:
        with db.begin_nested():
            row = db.execute(
                text("""
                    insert into users (tenant_id, role, member_code, full_name, email, phone_hash, phone_enc,
                                       phone_last4, secret_hash, secret_kind, consent_at, joined_on, whatsapp_opt_in)
                    values (:t, :r, :mc, :n, :e, :ph, :pe, :p4, :sh, :sk,
                            case when :c then now() else null end,
                            coalesce(:j, (select (now() at time zone timezone)::date from tenants where id = :t)), :wa)
                    returning id, member_code
                """),
                {
                    "t": tenant_id,
                    "r": role,
                    "mc": member_code,
                    "n": full_name.strip(),
                    "e": email.strip().lower() if email else None,
                    "ph": phone_hash(tenant_id, phone10) if phone10 else None,
                    "pe": encrypt_phone(phone10) if phone10 else None,
                    "p4": phone10[-4:] if phone10 else None,
                    "sh": hash_secret(secret),
                    "sk": kind,
                    "c": consent,
                    "j": joined_on,
                    "wa": bool(whatsapp_opt_in and phone10),
                },
            ).mappings().first()
    except IntegrityError:
        what = "mobile number" if role == "member" else "email"
        raise HTTPException(409, f"That {what} is already registered at this gym")
    return {"id": str(row["id"]), "member_code": row["member_code"]}


def masked_phone(last4: str | None) -> str:
    return f"••••• •{last4}" if last4 else ""


def full_phone(phone_enc: str | None) -> str | None:
    return decrypt_phone(phone_enc)
