"""
Create a gym (tenant) and its first admin account.

Run once per gym, from the backend folder, with DATABASE_URL and SECRET_KEY set:

    python seed.py --gym-name "Iron Gym" --admin-name "Owner" --email owner@example.com --password "a-strong-password"

It prints the Tenant ID. Gym members and staff log in with that Tenant ID plus their email and password.
"""
import argparse

from sqlalchemy import text

from app.db import SessionLocal, init_schema
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a gym and its first admin")
    parser.add_argument("--gym-name", required=True)
    parser.add_argument("--admin-name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--membership-price", type=int, default=1500, help="Monthly price in INR")
    args = parser.parse_args()

    if not 8 <= len(args.password) or len(args.password.encode()) > 72:
        raise SystemExit("Password must be at least 8 characters and at most 72 bytes")

    init_schema()
    db = SessionLocal()
    try:
        tenant_id = db.execute(
            text("insert into tenants (name, membership_price_inr) values (:n, :p) returning id"),
            {"n": args.gym_name, "p": args.membership_price},
        ).scalar()
        db.execute(
            text("""
                insert into users (tenant_id, full_name, email, password_hash, role)
                values (:t, :f, :e, :h, 'admin')
            """),
            {"t": tenant_id, "f": args.admin_name, "e": args.email.lower(), "h": hash_password(args.password)},
        )
        db.commit()
    finally:
        db.close()

    print(f"Gym created.\nTenant ID: {tenant_id}\nLog in with this Tenant ID, the admin email and password.")


if __name__ == "__main__":
    main()
