import json
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, normalise_phone
from ..config import settings
from ..crypto import decrypt_text, encrypt_text, phone_hash
from ..db import get_db
from ..security import (
    AnyUser, User, burn_time, check_throttle, client_ip, create_token, current_platform_admin,
    hash_secret, record_attempt, verify_secret,
)
from ..services import totp
from ..services.leads import mark_joined
from ..services.monitoring import security_event
from ..services.people import create_person, validate_password, validate_pin
from ..services.whatsapp import send_welcome_background
from ..themes import theme_out
from .branding import logo_version

router = APIRouter(prefix="/auth", tags=["auth"])

GENERIC_FAIL = "Those details don't match our records"


def _tenant_by_code(db, code: str):
    return db.execute(
        text("select id, code, name, active, theme, theme_a, theme_b from tenants where code = :c"),
        {"c": (code or "").strip().lower()},
    ).mappings().first()


def _issue(user_row, role: str) -> dict:
    lifetime = timedelta(days=settings.member_token_days) if role == "member" else timedelta(hours=settings.staff_token_hours)
    token = create_token(
        kind="user", subject=user_row["id"], version=user_row["token_version"],
        tenant_id=user_row["tenant_id"], lifetime=lifetime,
    )
    return {"access_token": token, "token_type": "bearer", "role": role}


class GymCode(BaseModel):
    gym_code: str = Field(..., min_length=3, max_length=30)


class StaffLoginIn(GymCode):
    email: str = Field(..., max_length=160)
    password: str = Field(..., max_length=200)


class MemberLoginIn(GymCode):
    phone: str = Field(..., max_length=20)
    pin: str = Field(..., max_length=10)


class JoinIn(GymCode):
    first_name: str = Field(..., min_length=1, max_length=60)
    phone: str = Field(..., max_length=20)
    pin: str = Field(..., max_length=10)
    pin_again: str = Field(..., max_length=10)
    consent: bool
    whatsapp_opt_in: bool = False


class ChangeSecretIn(BaseModel):
    current: str = Field(..., max_length=200)
    new: str = Field(..., max_length=200)


@router.get("/gym/{code}")
def gym_public(code: str, db=Depends(get_db)):
    """Public: lets the login and join pages show the gym's name for a code."""
    t = _tenant_by_code(db, code)
    if t is None or not t["active"]:
        raise HTTPException(404, "We couldn't find a gym with that code")
    return {"code": t["code"], "name": t["name"], "theme": theme_out(t), "logo_v": logo_version(db, str(t["id"]))}


@router.get("/gym/{code}/manifest.webmanifest")
def gym_manifest(code: str, db=Depends(get_db)):
    """
    Public: an app manifest per gym, so "Add to home screen" from a gym's link installs an app named after
    the gym that opens straight on that gym's sign-in page.
    """
    t = _tenant_by_code(db, code)
    if t is None or not t["active"]:
        raise HTTPException(404, "We couldn't find a gym with that code")
    app_url = settings.public_app_url.rstrip("/")
    icons = [{"src": f"{app_url}/icon-192.png", "sizes": "192x192", "type": "image/png"},
             {"src": f"{app_url}/icon-512.png", "sizes": "512x512", "type": "image/png"},
             {"src": f"{app_url}/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
    body = {
        "id": f"/g/{t['code']}", "name": t["name"], "short_name": t["name"][:12],
        "description": f"{t['name']} on Veltrix", "start_url": f"{app_url}/g/{t['code']}?source=app",
        "scope": f"{app_url}/", "display": "standalone", "background_color": "#0e0c10", "theme_color": "#0e0c10",
        "icons": icons,
    }
    return Response(json.dumps(body), media_type="application/manifest+json",
                    headers={"Cache-Control": "public, max-age=3600"})


def _note_failure(db, tenant, ip: str, key: str) -> None:
    """Writes a security event when failures pile up for one account (once, when the lock-out limit is reached)."""
    fails = db.execute(
        text("select count(*) from login_attempts where key = :k and not success and created_at > now() - interval '15 minutes'"),
        {"k": key},
    ).scalar()
    if fails == settings.login_max_failures:
        security_event(db, "login_locked", tenant_id=tenant["id"] if tenant else None, ip=ip,
                       detail=f"{fails} failed sign-ins in 15 minutes")
        db.commit()


def _login(db, request: Request, tenant, *, where: str, params: dict, secret: str, throttle_id: str, role_filter: str):
    ip = client_ip(request)
    key = f"{tenant['id'] if tenant else 'none'}|{throttle_id}"
    check_throttle(db, key, ip)
    user = None
    if tenant is not None and tenant["active"]:
        user = db.execute(
            text(f"""
                select id, tenant_id, role, secret_hash, token_version, active
                from users where tenant_id = :t and {where} and {role_filter}
            """),
            {"t": tenant["id"], **params},
        ).mappings().first()
    if user is None or not user["active"]:
        burn_time(secret)
        record_attempt(db, key, ip, False)
        _note_failure(db, tenant, ip, key)
        raise HTTPException(401, GENERIC_FAIL)
    if not verify_secret(secret, user["secret_hash"]):
        record_attempt(db, key, ip, False)
        _note_failure(db, tenant, ip, key)
        raise HTTPException(401, GENERIC_FAIL)
    record_attempt(db, key, ip, True)
    db.execute(text("update users set last_login_at = now() where id = :u"), {"u": user["id"]})
    db.commit()
    return _issue(user, user["role"])


@router.post("/staff/login")
def staff_login(body: StaffLoginIn, request: Request, db=Depends(get_db)):
    tenant = _tenant_by_code(db, body.gym_code)
    email = body.email.strip().lower()
    return _login(
        db, request, tenant, where="email = :e", params={"e": email}, secret=body.password,
        throttle_id=f"email:{email}", role_filter="role in ('admin', 'trainer')",
    )


@router.post("/member/login")
def member_login(body: MemberLoginIn, request: Request, db=Depends(get_db)):
    tenant = _tenant_by_code(db, body.gym_code)
    phone = normalise_phone(body.phone)
    ph = phone_hash(str(tenant["id"]), phone) if tenant else ""
    return _login(
        db, request, tenant, where="phone_hash = :p", params={"p": ph}, secret=body.pin,
        throttle_id=f"phone:{ph[:24]}", role_filter="role = 'member'",
    )


@router.post("/join", status_code=201)
def join(body: JoinIn, request: Request, background: BackgroundTasks, db=Depends(get_db)):
    """A member creates their own account from the gym's join link."""
    tenant = _tenant_by_code(db, body.gym_code)
    if tenant is None or not tenant["active"]:
        raise HTTPException(404, "We couldn't find a gym with that code")
    if not body.consent:
        raise HTTPException(422, "Please agree to your details being stored to continue")
    if body.pin != body.pin_again:
        raise HTTPException(422, "The two PINs don't match")
    validate_pin(body.pin)
    phone = normalise_phone(body.phone)

    ip = client_ip(request)
    recent = db.execute(
        text("select count(*) from login_attempts where key = :k and created_at > now() - interval '1 hour'"),
        {"k": f"join|{ip}"},
    ).scalar()
    if recent >= 10:
        raise HTTPException(429, "Too many sign-ups from this network. Please try again later.")

    person = create_person(
        db, str(tenant["id"]), role="member", full_name=body.first_name, phone10=phone, secret=body.pin, consent=True,
        whatsapp_opt_in=body.whatsapp_opt_in,
    )
    db.execute(text("insert into login_attempts (key, ip, success) values (:k, :ip, true)"), {"k": f"join|{ip}", "ip": ip})
    mark_joined(db, str(tenant["id"]), phone, person["id"])  # if this number was a lead, it is now Joined
    audit(db, tenant["id"], person["id"], "member.joined", person["member_code"])
    db.commit()
    user = db.execute(
        text("select id, tenant_id, role, token_version from users where id = :u"), {"u": person["id"]}
    ).mappings().first()
    background.add_task(send_welcome_background, str(tenant["id"]), person["id"])
    return _issue(user, "member")


@router.get("/me")
def me(user: User = AnyUser, db=Depends(get_db)):
    row = db.execute(
        text("""
            select u.full_name, u.email, u.role, u.member_code, u.phone_last4, u.secret_kind, u.whatsapp_opt_in,
                   exists(select 1 from member_profiles p where p.user_id = u.id) as has_profile,
                   u.ui_mode, (select p.age from member_profiles p where p.user_id = u.id) as age
            from users u where u.id = :u
        """),
        {"u": user.id},
    ).mappings().first()
    from ..tiers import features_for, tier_for

    tier = tier_for(db, user.tenant_id)
    look = db.execute(text("select theme, theme_a, theme_b from tenants where id = :t"), {"t": user.tenant_id}).mappings().first()
    return {
        **dict(row),
        "id": user.id,
        "tier": tier,
        "features": sorted(features_for(db, user.tenant_id)),
        "simple_ui": (row["ui_mode"] == "simple") or (row["ui_mode"] == "auto" and (row["age"] or 0) >= 40),
        "gym": {"name": user.tenant_name, "code": user.tenant_code, "timezone": user.timezone, "theme": theme_out(look),
                "logo_v": logo_version(db, user.tenant_id)},
        "payments_enabled": settings.payments_enabled,
        "support_session": bool(user.impersonated),
    }


@router.post("/change-secret")
def change_secret(body: ChangeSecretIn, user: User = AnyUser, db=Depends(get_db)):
    if user.impersonated:
        raise HTTPException(403, "A support session can't change the owner's sign-in details")
    row = db.execute(
        text("select secret_hash, secret_kind from users where id = :u"), {"u": user.id}
    ).mappings().first()
    if not verify_secret(body.current, row["secret_hash"]):
        raise HTTPException(400, "Your current " + ("PIN" if row["secret_kind"] == "pin" else "password") + " is not right")
    if row["secret_kind"] == "pin":
        validate_pin(body.new)
    else:
        validate_password(body.new)
    updated = db.execute(
        text("""
            update users set secret_hash = :h, token_version = token_version + 1
            where id = :u returning id, tenant_id, role, token_version
        """),
        {"h": hash_secret(body.new), "u": user.id},
    ).mappings().first()
    audit(db, user.tenant_id, user.id, "account.secret_changed", user.id)
    db.commit()
    # Other devices are signed out; this one gets a fresh token.
    return _issue(updated, updated["role"])


class UiModeIn(BaseModel):
    ui_mode: str = Field(..., pattern="^(auto|simple|full)$")


@router.put("/me/ui-mode")
def set_ui_mode(body: UiModeIn, user: User = AnyUser, db=Depends(get_db)):
    """Simple screens (large type, one thing at a time) or the full screens. 'auto' picks by age."""
    db.execute(text("update users set ui_mode = :m where id = :u"), {"m": body.ui_mode, "u": user.id})
    db.commit()
    return {"ok": True}


class WhatsAppPrefIn(BaseModel):
    opt_in: bool


@router.put("/me/whatsapp")
def set_whatsapp(body: WhatsAppPrefIn, user: User = AnyUser, db=Depends(get_db)):
    """Members choose whether the gym may send them membership updates on WhatsApp."""
    db.execute(text("update users set whatsapp_opt_in = :w where id = :u and phone_hash is not null"), {"w": body.opt_in, "u": user.id})
    audit(db, user.tenant_id, user.id, "member.whatsapp_opt_in", user.id, {"opt_in": body.opt_in})
    db.commit()
    return {"ok": True}


@router.post("/sign-out-everywhere")
def sign_out_everywhere(user: User = AnyUser, db=Depends(get_db)):
    if user.impersonated:
        raise HTTPException(403, "A support session can't sign the owner out")
    db.execute(text("update users set token_version = token_version + 1 where id = :u"), {"u": user.id})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- platform (Veltrix staff)

class PlatformLoginIn(BaseModel):
    email: str = Field(..., max_length=160)
    password: str = Field(..., max_length=200)
    code: str = Field("", max_length=10)  # the 6-digit code from the authenticator app, once 2FA is on


@router.post("/platform/login")
def platform_login(body: PlatformLoginIn, request: Request, db=Depends(get_db)):
    ip = client_ip(request)
    email = body.email.strip().lower()
    key = f"platform|{email}"
    check_throttle(db, key, ip)
    row = db.execute(
        text("""select id, password_hash, token_version, totp_enabled, totp_secret_enc, totp_last_step
                from platform_admins where email = :e"""),
        {"e": email},
    ).mappings().first()
    if row is None:
        burn_time(body.password)
    if row is None or not verify_secret(body.password, row["password_hash"]):
        record_attempt(db, key, ip, False)
        security_event(db, "platform_login_failed", ip=ip, detail=email[:120])
        db.commit()
        raise HTTPException(401, GENERIC_FAIL)
    if row["totp_enabled"]:
        if not body.code.strip():
            raise HTTPException(428, "Enter the 6-digit code from your authenticator app.")
        step = totp.verify(decrypt_text(row["totp_secret_enc"]), body.code, row["totp_last_step"])
        if step is None:
            record_attempt(db, key, ip, False)
            security_event(db, "platform_2fa_failed", ip=ip, detail=email[:120])
            db.commit()
            raise HTTPException(401, "That code isn't right or has already been used. Wait for the next one.")
        db.execute(text("update platform_admins set totp_last_step = :s where id = :i"), {"s": step, "i": row["id"]})
    record_attempt(db, key, ip, True)
    token = create_token(kind="platform", subject=row["id"], version=row["token_version"],
                         lifetime=timedelta(hours=settings.platform_token_hours))
    return {"access_token": token, "token_type": "bearer", "role": "platform"}


@router.get("/platform/me")
def platform_me(admin=Depends(current_platform_admin), db=Depends(get_db)):
    enabled = db.execute(text("select totp_enabled from platform_admins where id = :i"), {"i": admin.id}).scalar()
    return {"id": admin.id, "email": admin.email, "full_name": admin.full_name, "role": "platform",
            "totp_enabled": bool(enabled)}


class TotpCodeIn(BaseModel):
    code: str = Field("", max_length=10)
    password: str = Field(..., max_length=200)


@router.post("/platform/2fa/setup")
def platform_2fa_setup(admin=Depends(current_platform_admin), db=Depends(get_db)):
    """Starts two-factor set-up: returns the key and an otpauth link for the authenticator app. Not active until confirmed."""
    seed = totp.new_seed()
    db.execute(text("""update platform_admins set totp_secret_enc = :s, totp_enabled = false, totp_last_step = null
                       where id = :i"""), {"s": encrypt_text(seed), "i": admin.id})
    db.commit()
    return {"key": seed, "otpauth_uri": totp.provisioning_uri(seed, admin.email)}


@router.post("/platform/2fa/enable")
def platform_2fa_enable(body: TotpCodeIn, admin=Depends(current_platform_admin), db=Depends(get_db)):
    row = db.execute(text("select totp_secret_enc, password_hash from platform_admins where id = :i"),
                     {"i": admin.id}).mappings().first()
    if not row["totp_secret_enc"] or not verify_secret(body.password, row["password_hash"]):
        raise HTTPException(400, "Start set-up again and check your password")
    step = totp.verify(decrypt_text(row["totp_secret_enc"]), body.code)
    if step is None:
        raise HTTPException(400, "That code isn't right. Check the time on your phone and try the next code.")
    db.execute(text("update platform_admins set totp_enabled = true, totp_last_step = :s where id = :i"),
               {"s": step, "i": admin.id})
    db.commit()
    return {"ok": True}


@router.post("/platform/2fa/disable")
def platform_2fa_disable(body: TotpCodeIn, admin=Depends(current_platform_admin), db=Depends(get_db)):
    row = db.execute(text("""select totp_secret_enc, totp_enabled, password_hash, totp_last_step
                             from platform_admins where id = :i"""), {"i": admin.id}).mappings().first()
    if not verify_secret(body.password, row["password_hash"]):
        raise HTTPException(400, "Your password isn't right")
    if row["totp_enabled"] and totp.verify(decrypt_text(row["totp_secret_enc"]), body.code, row["totp_last_step"]) is None:
        raise HTTPException(400, "That code isn't right")
    db.execute(text("update platform_admins set totp_enabled = false, totp_secret_enc = null where id = :i"), {"i": admin.id})
    db.commit()
    return {"ok": True}
