"""
Subscriptions, payments and GST invoices.

A gym with a GSTIN issues tax invoices with GST split out. A gym without one issues plain receipts
(no tax line), because an unregistered business cannot charge GST.
"""
import json
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import text

from ..common import today_for
from .offers import bonus_text, period_end, quote


def financial_year(d: date) -> str:
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def tenant_tax(db, tenant_id: str) -> dict:
    return dict(db.execute(
        text("""
            select name, address, phone, gstin, gst_rate, prices_include_gst, invoice_prefix, timezone
            from tenants where id = :t
        """),
        {"t": tenant_id},
    ).mappings().first())


def plan_rate(plan: dict | None, tax: dict) -> Decimal:
    """
    The GST rate for one package: the package's own rate if the owner set one, else the gym's default.
    A gym without a GSTIN cannot charge GST, so the rate is always zero there.
    """
    if not tax["gstin"]:
        return Decimal(0)
    own = (plan or {}).get("gst_rate")
    return Decimal(str(own if own is not None else tax["gst_rate"]))


def charge_for(price_inr: int, tax: dict, plan: dict | None = None) -> dict:
    """Returns taxable value, tax and the total the member pays, in paise. `plan` supplies a per-package rate."""
    price = Decimal(price_inr) * 100
    rate = plan_rate(plan, tax)
    if rate == 0:
        return {"taxable": int(price), "tax": 0, "total": int(price), "rate": 0.0}
    if tax["prices_include_gst"]:
        taxable = (price * 100 / (100 + rate)).quantize(Decimal(1), ROUND_HALF_UP)
        return {"taxable": int(taxable), "tax": int(price - taxable), "total": int(price), "rate": float(rate)}
    gst = (price * rate / 100).quantize(Decimal(1), ROUND_HALF_UP)
    return {"taxable": int(price), "tax": int(gst), "total": int(price + gst), "rate": float(rate)}


def get_plan(db, tenant_id: str, plan_id: str, *, active_only: bool = True) -> dict:
    plan = db.execute(
        text("""
            select id, name, kind, duration_days, duration_months, bonus_months, bonus_days, benefits,
                   description, price_inr, active, activity, sessions, gst_rate
            from membership_plans where id = :p and tenant_id = :t
        """),
        {"p": plan_id, "t": tenant_id},
    ).mappings().first()
    if plan is None or (active_only and not plan["active"]):
        raise HTTPException(404, "That plan is not available")
    return dict(plan)


def next_start(db, user_id: str, kind: str, today: date, activity: str = "") -> date:
    """A renewal starts the day after the current one ends, or today if lapsed. Activities renew one by one."""
    last_end = db.execute(
        text("""
            select max(ends_on) from subscriptions
            where user_id = :u and kind = :k and status = 'active' and (:k <> 'activity' or activity = :a)
        """),
        {"u": user_id, "k": kind, "a": activity},
    ).scalar()
    if last_end and last_end >= today:
        return last_end + timedelta(days=1)
    return today


ADD_ON_KINDS = ("pt", "activity")


def require_base_membership(db, user_id: str, today: date) -> None:
    """Personal training and activities are add-ons: the member needs a current or booked membership first."""
    has = db.execute(
        text("""select exists(select 1 from subscriptions where user_id = :u and kind = 'membership'
                              and status = 'active' and ends_on >= :d)"""),
        {"u": user_id, "d": today},
    ).scalar()
    if not has:
        raise HTTPException(409, "Personal training and activities are add-ons. Add a membership for this member first.")


def add_subscription(db, tenant_id: str, user_id: str, plan: dict, payment_id: str | None,
                     price_inr: int, starts_on: date | None, today: date, q: dict | None = None) -> dict:
    """`q` is the quote (bonus months/days, offer) used for the sale; None means the plan as it stands."""
    q = q or {"bonus_months": plan.get("bonus_months") or 0, "bonus_days": plan.get("bonus_days") or 0,
              "bonus_label": bonus_text(plan.get("bonus_months") or 0, plan.get("bonus_days") or 0), "offer_id": None}
    # Lock the member row so two renewals can't compute the same start date.
    db.execute(text("select id from users where id = :u for update"), {"u": user_id})
    start = starts_on or next_start(db, user_id, plan["kind"], today, plan.get("activity") or "")
    end = period_end(start, plan, q["bonus_months"], q["bonus_days"])
    row = db.execute(
        text("""
            insert into subscriptions (tenant_id, user_id, plan_id, plan_name, kind, starts_on, ends_on, price_inr,
                                       payment_id, bonus_label, offer_id, activity, sessions_total, trainer_id)
            values (:t, :u, :p, :n, :k, :s, :e, :pr, :pay, :bl, :o, :act, :ses,
                    (select trainer_id from coach_assignments where member_id = :u and :k = 'pt'))
            returning id, starts_on, ends_on
        """),
        {"t": tenant_id, "u": user_id, "p": plan["id"], "n": plan["name"], "k": plan["kind"],
         "s": start, "e": end, "pr": price_inr, "pay": payment_id, "bl": q.get("bonus_label", ""), "o": q.get("offer_id"),
         "act": plan.get("activity") or "", "ses": plan.get("sessions")},
    ).mappings().first()
    if payment_id:
        from .levels import add_xp
        add_xp(db, tenant_id, user_id, "renewal", str(payment_id))
    return {"id": str(row["id"]), "starts_on": row["starts_on"].isoformat(), "ends_on": row["ends_on"].isoformat()}


def issue_invoice(db, tenant_id: str, payment_id: str) -> dict:
    """Creates the invoice for a paid membership/PT payment. Idempotent per payment."""
    existing = db.execute(
        text("select id, number from invoices where payment_id = :p"), {"p": payment_id}
    ).mappings().first()
    if existing:
        return {"id": str(existing["id"]), "number": existing["number"]}

    pay = db.execute(
        text("""
            select p.id, p.user_id, p.amount_paise, p.description, p.purpose, p.method, p.paid_at, p.gst_rate,
                   u.full_name, u.member_code
            from payments p join users u on u.id = p.user_id
            where p.id = :p and p.tenant_id = :t and p.status = 'paid'
        """),
        {"p": payment_id, "t": tenant_id},
    ).mappings().first()
    if pay is None:
        raise HTTPException(404, "Paid payment not found")

    tax = tenant_tax(db, tenant_id)
    today = today_for(tax["timezone"])
    # The invoice date is the payment date in the gym's time zone, not the server's (UTC).
    issued = pay["paid_at"].astimezone(ZoneInfo(tax["timezone"])).date() if pay["paid_at"] else today
    fy = financial_year(issued)
    seq = db.execute(
        text("""
            insert into invoice_counters (tenant_id, fy, last_seq) values (:t, :fy, 1)
            on conflict (tenant_id, fy) do update set last_seq = invoice_counters.last_seq + 1
            returning last_seq
        """),
        {"t": tenant_id, "fy": fy},
    ).scalar()
    number = f"{tax['invoice_prefix']}/{fy}/{seq:04d}"

    total = pay["amount_paise"]
    # The rate frozen on the payment wins; older payments (before per-package GST) fall back to the gym rate.
    rate = (Decimal(0) if not tax["gstin"]
            else Decimal(str(pay["gst_rate"])) if pay["gst_rate"] is not None else Decimal(str(tax["gst_rate"])))
    taxable = int((Decimal(total) * 100 / (100 + rate)).quantize(Decimal(1), ROUND_HALF_UP)) if rate else total
    sub = db.execute(
        text("select plan_name, starts_on, ends_on from subscriptions where payment_id = :p order by created_at limit 1"),
        {"p": payment_id},
    ).mappings().first()
    lines = [{
        "description": pay["description"] or pay["purpose"].title(),
        "sac": "999723" if tax["gstin"] else "",  # SAC for physical well-being services (gyms)
        "qty": 1,
        "amount_paise": taxable,
    }]
    seller = {"name": tax["name"], "address": tax["address"], "phone": tax["phone"], "gstin": tax["gstin"]}
    row = db.execute(
        text("""
            insert into invoices (tenant_id, payment_id, user_id, number, fy, seq, issued_on, bill_to_name,
                                  seller, lines, gst_rate, taxable_paise, tax_paise, total_paise,
                                  plan_name, period_from, period_to)
            values (:t, :p, :u, :n, :fy, :s, :d, :b, cast(:seller as jsonb), cast(:lines as jsonb), :r, :tx, :tax, :tot,
                    :pn, :pf, :pt)
            returning id
        """),
        {
            "t": tenant_id, "p": payment_id, "u": pay["user_id"], "n": number, "fy": fy, "s": seq, "d": issued,
            "b": f"{pay['full_name']} ({pay['member_code']})" if pay["member_code"] else pay["full_name"],
            "seller": json.dumps(seller), "lines": json.dumps(lines), "r": float(rate),
            "tx": taxable, "tax": total - taxable, "tot": total,
            "pn": sub["plan_name"] if sub else "", "pf": sub["starts_on"] if sub else None,
            "pt": sub["ends_on"] if sub else None,
        },
    ).scalar()
    return {"id": str(row), "number": number}


def record_offline_payment(db, *, tenant_id: str, member_id: str, plan: dict, method: str, amount_inr: int | None,
                           reference: str, starts_on: date | None, recorded_by: str, offer_id: str | None = None) -> dict:
    """A payment taken at the desk. If no amount is given, the plan price after the offer is charged."""
    tax = tenant_tax(db, tenant_id)
    today = today_for(tax["timezone"])
    if plan["kind"] in ADD_ON_KINDS:
        require_base_membership(db, member_id, starts_on or today)
    q = quote(db, tenant_id, plan, offer_id, today)
    amount = q["price_inr"] if amount_inr is None else amount_inr
    charge = charge_for(amount, tax, plan)
    pay_id = db.execute(
        text("""
            insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, plan_id, description,
                                  reference, recorded_by, paid_at, offer_id, list_price_inr, bonus_months, bonus_days,
                                  gst_rate)
            values (:t, :u, :pu, :m, 'paid', :a, :pl, :d, :r, :by, now(), :o, :lp, :bm, :bd, :gr)
            returning id
        """),
        {
            "t": tenant_id, "u": member_id, "pu": plan["kind"], "m": method, "a": charge["total"],
            "pl": plan["id"], "d": q["description"], "r": reference.strip(), "by": recorded_by,
            "o": q["offer_id"], "lp": q["list_price_inr"], "bm": q["bonus_months"], "bd": q["bonus_days"],
            "gr": charge["rate"],
        },
    ).scalar()
    sub = add_subscription(db, tenant_id, member_id, plan, str(pay_id), amount, starts_on, today, q)
    inv = issue_invoice(db, tenant_id, str(pay_id))
    return {"payment_id": str(pay_id), "subscription": sub, "invoice": inv, "amount_paise": charge["total"],
            "description": q["description"]}


def membership_status(db, user_id: str, today: date) -> dict:
    """Membership, PT add-on (with sessions used) and activity add-ons for one member."""
    rows = db.execute(
        text("""
            select s.id, s.kind, s.plan_name, s.activity, s.starts_on, s.ends_on, s.sessions_total, s.trainer_id,
                   tr.full_name as trainer_name
            from subscriptions s left join users tr on tr.id = s.trainer_id
            where s.user_id = :u and s.status = 'active' and s.ends_on >= :d
            order by s.starts_on
        """),
        {"u": user_id, "d": today},
    ).mappings().all()
    out = {}
    for kind in ("membership", "pt"):
        mine = [r for r in rows if r["kind"] == kind]
        current = next((r for r in mine if r["starts_on"] <= today), None)
        out[kind] = {
            "active": current is not None,
            "plan_name": current["plan_name"] if current else None,
            "valid_until": max(r["ends_on"] for r in mine).isoformat() if mine else None,
            "days_left": (max(r["ends_on"] for r in mine) - today).days + 1 if mine else 0,
        }
    pt_now = next((r for r in rows if r["kind"] == "pt" and r["starts_on"] <= today), None)
    if pt_now is not None:
        used = db.execute(
            text("""select count(*) from pt_logs where client_id = :u
                    and (session_date at time zone (select timezone from tenants where id = pt_logs.tenant_id))::date
                        between :f and :e"""),
            {"u": user_id, "f": pt_now["starts_on"], "e": pt_now["ends_on"]},
        ).scalar()
        total = pt_now["sessions_total"]
        out["pt"].update({"sessions_total": total, "sessions_used": used,
                          "sessions_left": max(total - used, 0) if total else None,
                          "trainer_name": pt_now["trainer_name"]})
    out["activities"] = [
        {"activity": r["activity"] or r["plan_name"], "plan_name": r["plan_name"], "starts_on": r["starts_on"].isoformat(),
         "valid_until": r["ends_on"].isoformat(), "days_left": (r["ends_on"] - today).days + 1}
        for r in rows if r["kind"] == "activity" and r["starts_on"] <= today
    ]
    if not out["membership"]["valid_until"]:
        last = db.execute(
            text("select max(ends_on) from subscriptions where user_id = :u and kind = 'membership' and status = 'active'"),
            {"u": user_id},
        ).scalar()
        out["membership"]["expired_on"] = last.isoformat() if last else None
    return out
