"""
Creates (or resets) a Veltrix platform admin: the account you use to onboard gyms.

    python -m scripts.create_platform_admin --email you@veltrix.in --name "Your Name"

You'll be asked for the password, so it never lands in your shell history.
"""
import argparse
import getpass

from sqlalchemy import text

from app.db import SessionLocal, run_migrations
from app.security import hash_secret


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--password", help="Optional; prompted if missing")
    args = ap.parse_args()
    password = args.password or getpass.getpass("Password (12+ characters): ")
    if len(password) < 12:
        raise SystemExit("Use at least 12 characters for the platform password")
    run_migrations()
    with SessionLocal() as db:
        db.execute(
            text("""
                insert into platform_admins (email, full_name, password_hash) values (:e, :n, :h)
                on conflict (email) do update set full_name = excluded.full_name, password_hash = excluded.password_hash,
                  token_version = platform_admins.token_version + 1
            """),
            {"e": args.email.strip().lower(), "n": args.name.strip(), "h": hash_secret(password)},
        )
        db.commit()
    print(f"Platform admin ready: {args.email}")


if __name__ == "__main__":
    main()
