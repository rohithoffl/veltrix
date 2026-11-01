import logging
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from .config import settings

log = logging.getLogger("veltrix.db")

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    pool_recycle=300,
    # Supabase's transaction pooler (port 6543) does not support prepared statements.
    connect_args={"prepare_threshold": None, "connect_timeout": 15},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_LOCK_ID = 727_272_001  # arbitrary constant for pg_advisory_lock


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> list[str]:
    """
    Applies every migrations/NNNN_name.sql file not applied yet, in order, each in its own transaction.

    Uses transaction-scoped advisory locks (pg_advisory_xact_lock), which are safe behind Supabase's
    transaction pooler: the lock is released with the transaction, so it can't leak to another client.
    Two app instances starting at once simply queue on the lock, and the second one skips work already done.
    """
    applied_now: list[str] = []
    with engine.connect() as conn:
        with conn.begin():
            conn.execute(text("select pg_advisory_xact_lock(:id)"), {"id": _LOCK_ID})
            conn.execute(text("""
                create table if not exists schema_migrations (
                  version text primary key,
                  applied_at timestamptz not null default now()
                )
            """))
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = path.stem
            with conn.begin():
                conn.execute(text("select pg_advisory_xact_lock(:id)"), {"id": _LOCK_ID})
                done = conn.execute(text("select 1 from schema_migrations where version = :v"), {"v": version}).first()
                if done:
                    continue
                log.info("applying migration %s", version)
                # Run through the raw driver cursor with no parameters, so '%' in SQL is literal.
                with conn.connection.cursor() as cur:
                    cur.execute(path.read_text())
                conn.execute(text("insert into schema_migrations (version) values (:v)"), {"v": version})
                applied_now.append(version)
    return applied_now
