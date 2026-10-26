import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text

from .config import settings
from .db import engine, run_migrations
from .observability import RequestContextMiddleware, install_error_handlers, setup_logging
from .routers import attendance, auth, billing, coach, coaching, dashboard, gym, members, platform, shifts, shop

setup_logging()
log = logging.getLogger("veltrix")

VERSION = "2.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    applied = run_migrations()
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

for module in (auth, platform, gym, members, billing, shop, dashboard, attendance, shifts, coaching, coach):
    app.include_router(module.router)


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
