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
    connect_args={"prepare_threshold": None},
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
    Applies every migrations/NNNN_name.sql file that has not been applied yet, in order, each in its
    own transaction. An advisory lock stops two app instances from migrating at the same time.
    """
    applied_now: list[str] = []
    with engine.connect() as conn:
        conn.execute(text("select pg_advisory_lock(:id)"), {"id": _LOCK_ID})
        try:
            conn.execute(text("""
                create table if not exists schema_migrations (
                  version text primary key,
                  applied_at timestamptz not null default now()
                )
            """))
            conn.commit()
            done = {r[0] for r in conn.execute(text("select version from schema_migrations"))}
            conn.commit()
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                version = path.stem
                if version in done:
                    continue
                log.info("applying migration %s", version)
                with conn.begin():
                    # Run through the raw driver cursor with no parameters, so '%' in SQL is literal.
                    with conn.connection.cursor() as cur:
                        cur.execute(path.read_text())
                    conn.execute(text("insert into schema_migrations (version) values (:v)"), {"v": version})
                applied_now.append(version)
        finally:
            conn.execute(text("select pg_advisory_unlock(:id)"), {"id": _LOCK_ID})
            conn.commit()
    return applied_now
