import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text

from .config import settings
from .db import engine, run_migrations
from .observability import RequestContextMiddleware, install_error_handlers, setup_logging
from .routers import (
    attendance, auth, billing, branding, coach, coaching, dashboard, facilities, gym, leads, members, notifications, pay, platform,
    platform_invoices, play, rewards, shifts, shop,
)
from .tiers import require_feature

setup_logging()
log = logging.getLogger("veltrix")

VERSION = "2.3.0"


def bootstrap_platform_admin() -> None:
    """
    Render's free plan has no Shell, so the first Veltrix team account is created from env vars:
    PLATFORM_ADMIN_EMAIL and PLATFORM_ADMIN_PASSWORD. It is only created if that email doesn't exist
    yet; an existing account is never overwritten. Remove both variables after your first sign-in.
    """
    import os

    from .db import SessionLocal
    from .security import hash_secret

    email = os.getenv("PLATFORM_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("PLATFORM_ADMIN_PASSWORD", "")
    if not email or not password:
        return
    if len(password) < 12:
        log.error("PLATFORM_ADMIN_PASSWORD must be at least 12 characters; platform account not created")
        return
    with SessionLocal() as db:
        created = db.execute(
            text("""insert into platform_admins (email, full_name, password_hash) values (:e, 'Veltrix team', :h)
                    on conflict (email) do nothing returning id"""),
            {"e": email, "h": hash_secret(password)},
        ).first()
        db.commit()
    if created:
        log.warning("created platform admin %s from environment variables; remove PLATFORM_ADMIN_* now", email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    applied = run_migrations()
    bootstrap_platform_admin()
    log.info("startup complete (env=%s, migrations applied now: %s)", settings.env, applied or "none")
    yield


app = FastAPI(
    title="Veltrix API",
    version=VERSION,
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Content-Disposition"],
    max_age=600,
)
install_error_handlers(app)

for module in (auth, platform, branding, gym, members, billing, dashboard, attendance, coaching, coach, notifications):
    app.include_router(module.router)
app.include_router(billing.public_router)
app.include_router(platform_invoices.router)
app.include_router(platform_invoices.public_router)
app.include_router(leads.public_router)  # public enquiry form; checks the gym's "leads" switch itself

# Modules the Veltrix team can switch off for a single gym. The tier and any per-gym switch are checked on the server,
# so hiding a menu item in the app is never the only protection.
for module, feature in ((shifts, "shifts"), (rewards, "rewards"), (play, "play"), (facilities, "facilities"), (leads, "leads")):
    app.include_router(module.router, dependencies=[Depends(require_feature(feature))])


# The shop is gated section by section inside the router (store, supplements, cafe, marketplace).
app.include_router(shop.router)
app.include_router(pay.router)


@app.get("/health")
def health():
    """Liveness: the process is up."""
    return {"status": "ok", "version": VERSION}


@app.get("/ready")
def ready():
    """Readiness: the database answers. Also used by the keep-alive ping so Supabase stays awake."""
    with engine.connect() as conn:
        conn.execute(text("select 1"))
    return {"status": "ready"}
