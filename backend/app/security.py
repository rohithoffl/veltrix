"""
Authentication and authorisation.

Tokens carry the account id, the gym id and a token version. Every request re-reads the account, so a
role change, deactivation, deletion or password/PIN change takes effect immediately (the version is
bumped and old tokens stop working).
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text

from .config import settings
from .db import get_db

_bearer = HTTPBearer(auto_error=False)
_ALG = "HS256"


def hash_secret(secret: str) -> str:
    return bcrypt.hashpw(secret.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_secret(secret: str, secret_hash: str) -> bool:
    try:
        return bcrypt.checkpw(secret.encode(), secret_hash.encode())
    except ValueError:
        return False


# A real hash to compare against when the account doesn't exist, so response timing doesn't reveal it.
_DUMMY_HASH = hash_secret("timing-equaliser")


def burn_time(secret: str) -> None:
    verify_secret(secret, _DUMMY_HASH)


def create_token(*, kind: str, subject, version: int, tenant_id=None, lifetime: timedelta, extra: dict | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(subject), "knd": kind, "ver": version, "iat": now, "exp": now + lifetime}
    if tenant_id is not None:
        payload["tid"] = str(tenant_id)
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=_ALG)


def _decode(creds: HTTPAuthorizationCredentials | None) -> dict:
    if creds is None:
        raise HTTPException(401, "Please sign in")
    try:
        return jwt.decode(creds.credentials, settings.secret_key, algorithms=[_ALG])
    except jwt.PyJWTError:
        raise HTTPException(401, "Your session has ended. Please sign in again.")


@dataclass(frozen=True)
class User:
    id: str
    tenant_id: str
    role: str
    full_name: str
    timezone: str
    tenant_name: str
    tenant_code: str
    impersonated: bool = False  # true when a Veltrix admin opened this gym "as the owner" for support

    def __getitem__(self, key):  # lets routers use user["id"] as well as user.id
        return getattr(self, key)


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db=Depends(get_db),
) -> User:
    payload = _decode(creds)
    if payload.get("knd") != "user":
        raise HTTPException(401, "Please sign in")
    row = db.execute(
        text("""
            select u.id, u.tenant_id, u.role, u.full_name, u.active, u.token_version,
                   t.timezone, t.name as tenant_name, t.code as tenant_code, t.active as tenant_active
            from users u join tenants t on t.id = u.tenant_id
            where u.id = :u
        """),
        {"u": payload["sub"]},
    ).mappings().first()
    if (
        row is None
        or str(row["tenant_id"]) != payload.get("tid")
        or row["token_version"] != payload.get("ver")
        or not row["active"]
    ):
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    if not row["tenant_active"]:
        raise HTTPException(403, "This gym's Veltrix account is paused. Please contact the gym.")
    user = User(
        id=str(row["id"]),
        tenant_id=str(row["tenant_id"]),
        role=row["role"],
        full_name=row["full_name"],
        timezone=row["timezone"],
        tenant_name=row["tenant_name"],
        tenant_code=row["tenant_code"],
        impersonated=bool(payload.get("imp")),
    )
    request.state.user_id = user.id
    request.state.tenant_id = user.tenant_id
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this area")
        return user

    return checker


AdminUser = Depends(require_roles("admin"))
StaffUser = Depends(require_roles("admin", "trainer"))
MemberUser = Depends(require_roles("member"))
AnyUser = Depends(current_user)


@dataclass(frozen=True)
class PlatformAdmin:
    id: str
    email: str
    full_name: str


def current_platform_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db=Depends(get_db),
) -> PlatformAdmin:
    payload = _decode(creds)
    if payload.get("knd") != "platform":
        raise HTTPException(403, "Platform access only")
    row = db.execute(
        text("select id, email, full_name, token_version from platform_admins where id = :i"),
        {"i": payload["sub"]},
    ).mappings().first()
    if row is None or row["token_version"] != payload.get("ver"):
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return PlatformAdmin(id=str(row["id"]), email=row["email"], full_name=row["full_name"])


# ---------------------------------------------------------------- login throttling

def client_ip(request: Request) -> str:
    # Render's proxy appends the real client address to X-Forwarded-For. Anything before it was sent by
    # the client and can be forged, so only the last entry is trusted.
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[-1].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def check_throttle(db, key: str, ip: str) -> None:
    window = f"{settings.login_window_minutes} minutes"
    counts = db.execute(
        text(f"""
            select
              count(*) filter (where key = :k and not success) as key_fail,
              count(*) filter (where ip = :ip and not success) as ip_fail
            from login_attempts
            where created_at > now() - interval '{window}' and (key = :k or ip = :ip)
        """),
        {"k": key, "ip": ip},
    ).mappings().first()
    if counts["key_fail"] >= settings.login_max_failures or counts["ip_fail"] >= settings.login_ip_max_failures:
        raise HTTPException(
            429,
            f"Too many failed attempts. Please wait {settings.login_window_minutes} minutes and try again.",
        )


def record_attempt(db, key: str, ip: str, success: bool) -> None:
    db.execute(
        text("insert into login_attempts (key, ip, success) values (:k, :ip, :s)"),
        {"k": key, "ip": ip, "s": success},
    )
    if success:
        # A successful sign-in clears the failure count for that account.
        db.execute(text("delete from login_attempts where key = :k and not success"), {"k": key})
    db.execute(text("delete from login_attempts where created_at < now() - interval '2 days'"))
    db.commit()
