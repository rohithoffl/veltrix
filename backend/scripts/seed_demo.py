"""
Creates a demo gym with a year of realistic history, for sales demos and testing the UI.
Never run this against a real gym's database. It refuses if the gym code already exists.

    python -m scripts.seed_demo --code demo --owner-email owner@demo.in --owner-password "demo-owner-2026"

Prints sign-in details for the owner, a trainer and a member.
"""
import argparse
import json
import random
import time as clock
import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.crypto import encrypt_phone, phone_hash
from app.db import SessionLocal, run_migrations
from app.plan_engine import generate
from app.security import hash_secret
from app.services.billing import issue_invoice
from app.routers.attendance import save_streak
from app.services.gamification import add_default_rewards, award_badges, award_rewards
from app.services.levels import check_challenges, record_pr
from app.services.streaks import Streak, count_day
from app.services.offers import bonus_text, period_end, plan_length
from app.services.coaching import create_plan, week_start

IST = ZoneInfo("Asia/Kolkata")
FIRST = ("Aarav Vivaan Aditya Arjun Sai Reyansh Krishna Ishaan Rohan Kabir Ananya Diya Priya Aditi Saanvi Meera "
         "Kavya Isha Riya Sneha Rahul Vikram Karthik Nikhil Pooja Neha Divya Shreya Tanvi Varun Harsh Manish "
         "Lakshmi Deepa Anjali Suresh Ganesh Farhan Imran Zoya Ayesha Joseph Maria Gurpreet Simran Tenzin").split()
LAST = ("Sharma Verma Iyer Reddy Nair Menon Rao Gupta Patel Shah Kulkarni Desai Joshi Singh Khan Das Pillai "
        "Hegde Shetty Bhat Naidu Mehta Kapoor Chopra Banerjee Mukherjee Fernandes D'Souza").split()
STORE = [("Whey Protein Shake", "Shakes", 120), ("Cold Coffee (no sugar)", "Drinks", 90), ("Electrolyte Drink", "Drinks", 60),
         ("Coconut Water", "Drinks", 50), ("Protein Bar", "Snacks", 110), ("Peanut Butter Toast", "Snacks", 70),
         ("Black Coffee", "Drinks", 40), ("Mineral Water 1L", "Drinks", 25), ("Banana", "Snacks", 15), ("BCAA Drink", "Drinks", 80)]


def at(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m), IST)


_T0 = clock.time()


def step(msg: str) -> None:
    """Progress line, printed straight away so a slow network never looks like a freeze."""
    print(f"[{clock.time() - _T0:5.0f}s] {msg}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", default="demo")
    ap.add_argument("--name", default="Iron Temple Fitness")
    ap.add_argument("--owner-email", default="owner@demo.in")
    ap.add_argument("--owner-password", default="demo-owner-2026")
    ap.add_argument("--members", type=int, default=140)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--member-phone", default="", help="YOUR mobile number for the demo member, so WhatsApp demo messages reach you")
    ap.add_argument("--reset", action="store_true", help="Delete this demo gym first (only gyms on the 'demo' platform plan)")
    args = ap.parse_args()
    rnd = random.Random(args.seed)
    step("Connecting to the database and checking tables…")
    try:
        run_migrations()
    except OperationalError as e:
        first = str(e.orig).strip().splitlines()[0] if getattr(e, "orig", None) else str(e).splitlines()[0]
        raise SystemExit(
            "\nCouldn't connect to the database: " + first + "\n"
            "Check DATABASE_URL in this window: it must be the Supabase *Transaction pooler* URI (port 6543),\n"
            "with your real database password in place of [YOUR-PASSWORD], and no brackets left in it."
        )
    step("Connected. Building the demo gym (about 2 to 4 minutes over the internet; please wait)…")
    db = SessionLocal()
    today = datetime.now(IST).date()

    existing = db.execute(text("select platform_plan from tenants where code = :c"), {"c": args.code}).first()
    if existing and args.reset:
        if existing[0] != "demo":
            raise SystemExit(f"'{args.code}' is a real gym, not a demo. Refusing to delete it.")
        db.execute(text("delete from tenants where code = :c"), {"c": args.code})
        db.commit()
    elif existing:
        raise SystemExit(f"A gym with code '{args.code}' already exists. Pick another --code, or add --reset to rebuild a demo gym.")

    t = str(db.execute(text("""
        insert into tenants (code, name, phone, address, gstin, invoice_prefix, platform_plan, tier)
        values (:c, :n, '+91 80 4123 9876', '2nd Floor, 14 MG Road, Indiranagar, Bengaluru 560038', '29AAGCI1234K1Z5', 'ITF', 'demo', 'pro')
        returning id
    """), {"c": args.code, "n": args.name}).scalar())
    db.execute(text("insert into gym_locations values (:t, 'Iron Temple, Indiranagar', 12.9784, 77.6408, 80)"), {"t": t})
    add_default_rewards(db, t)
    db.execute(text("""insert into rewards (tenant_id, name, kind, threshold, gift, gift_text) values
                       (:t, '30-day streak', 'streak', 30, 'store_item', 'A free shake or drink from the fridge'),
                       (:t, '100 visits', 'visits', 100, 'custom', 'A free Iron Temple T-shirt')"""), {"t": t})

    # The demo gym shows off packages: "9 months + 1 free" and "12 months + 2 free", plus benefits.
    demo_plans = [
        ("Monthly", "membership", 1, 1500, 1, 0, []),
        ("Quarterly", "membership", 3, 4000, 2, 0, ["1 free body composition scan"]),
        ("9 months + 1 free", "membership", 9, 10500, 3, 1, ["Free diet consultation"]),
        ("Annual + 2 months free", "membership", 12, 13000, 4, 2, ["4 guest passes", "Free locker"]),
        ("PT: 12 sessions / month", "pt", 1, 6000, 5, 0, ["12 one-to-one sessions", "Monthly progress review"]),
    ]
    plans = {}
    for name, kind, months, price, sort, bonus, benefits in demo_plans:
        plans[name] = dict(db.execute(text("""
            insert into membership_plans (tenant_id, name, kind, duration_days, duration_months, price_inr, sort, bonus_months, benefits)
            values (:t, :n, :k, :d, :m, :p, :s, :b, :bf)
            returning id, name, kind, duration_days, duration_months, bonus_months, bonus_days, price_inr
        """), {"t": t, "n": name, "k": kind, "d": months * 30, "m": months, "p": price, "s": sort, "b": bonus, "bf": benefits}).mappings().first())
    db.execute(text("""
        insert into offers (tenant_id, name, description, kind, value, plan_ids, valid_from, valid_until)
        values (:t, 'Diwali offer', 'Join or renew before the offer ends', 'bonus_months', 1, '{}', :f, :u),
               (:t, 'Student discount', 'Show a valid college ID at the desk', 'percent_off', 15, '{}', null, null)
    """), {"t": t, "f": today - timedelta(days=10), "u": today + timedelta(days=18)})

    def person(role, name, email=None, phone=None, secret="", joined=None, code=None):
        return str(db.execute(text("""
            insert into users (tenant_id, role, member_code, full_name, email, phone_hash, phone_enc, phone_last4,
                               secret_hash, secret_kind, consent_at, joined_on, created_at)
            values (:t, :r, :mc, :n, :e, :ph, :pe, :p4, :h, :k, :c, :j, :ca) returning id
        """), {"t": t, "r": role, "mc": code, "n": name, "e": email, "ph": phone_hash(t, phone) if phone else None,
               "pe": encrypt_phone(phone) if phone else None, "p4": phone[-4:] if phone else None,
               "h": secret, "k": "pin" if role == "member" else "password",
               "c": at(joined or today, 9) if role == "member" else None, "j": joined or today,
               "ca": at(joined or today, 9)}).scalar())

    owner = person("admin", "Vikram Rao", email=args.owner_email, secret=hash_secret(args.owner_password), joined=today - timedelta(days=400))
    trainer_pw = "demo-trainer-2026"
    trainer_hash = hash_secret(trainer_pw)
    trainers = [person("trainer", n, email=e, secret=trainer_hash, joined=today - timedelta(days=380))
                for n, e in [("Tara Menon", f"tara@{args.code}.in"), ("Arjun Shetty", f"arjun@{args.code}.in"), ("Farhan Khan", f"farhan@{args.code}.in")]]

    pin_hash = hash_secret("2580")
    members = []
    used_phones = set()
    for i in range(args.members):
        # More sign-ups in Jan (resolutions) and Jun-Jul; a steady trickle otherwise.
        while True:
            days_ago = int(rnd.triangular(0, 365, 90))
            j = today - timedelta(days=days_ago)
            weight = {1: 1.8, 6: 1.3, 7: 1.3, 10: 1.2}.get(j.month, 1.0)
            if rnd.random() < weight / 1.8:
                break
        while True:
            phone = f"{rnd.choice('6789')}{rnd.randrange(10**8, 10**9)}"
            if phone not in used_phones:
                used_phones.add(phone)
                break
        name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        code = f"C{i + 1:03d}"
        uid = person("member", name, phone=phone, secret=pin_hash, joined=j, code=code)
        members.append({"id": uid, "name": name, "joined": j, "phone": phone, "code": code})
    db.execute(text("update tenants set next_member_no = :n where id = :t"), {"n": args.members + 1, "t": t})

    step("Members created. Adding a year of payments and invoices (the slowest step)…")
    # Subscriptions and payments, in date order so invoice numbers run chronologically.
    events = []
    for m in members:
        start = m["joined"]
        loyalty = rnd.random()
        while start <= today:
            plan = rnd.choices(["Monthly", "Quarterly", "9 months + 1 free", "Annual + 2 months free"], weights=[50, 28, 12, 10])[0]
            p = plans[plan]
            events.append((start, m, p))
            end = period_end(start, p, p["bonus_months"])
            if rnd.random() < 0.18:
                events.append((start + timedelta(days=rnd.randint(0, 5)), m, plans["PT: 12 sessions / month"]))
            # Most renew on time, some lapse for good.
            if rnd.random() > 0.72 + 0.25 * loyalty:
                break
            start = end + timedelta(days=1 if rnd.random() < 0.8 else rnd.randint(3, 20))
    events.sort(key=lambda e: e[0])
    for d, m, p in events:
        if d > today:
            continue
        price = p["price_inr"] if rnd.random() > 0.1 else int(p["price_inr"] * 0.9)
        paid_at = at(d, rnd.choice([7, 8, 9, 18, 19, 20]), rnd.randint(0, 59))
        pay = str(db.execute(text("""
            insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, plan_id, description,
                                  recorded_by, created_at, paid_at)
            values (:t, :u, :pu, :me, 'paid', :a, :pl, :de, :by, :at, :at) returning id
        """), {"t": t, "u": m["id"], "pu": p["kind"], "me": rnd.choices(["upi", "cash", "card", "bank"], weights=[58, 25, 14, 3])[0],
               "a": price * 100, "pl": p["id"], "de": f"{p['name']} ({plan_length(p)})", "by": owner, "at": paid_at}).scalar())
        db.execute(text("""
            insert into subscriptions (tenant_id, user_id, plan_id, plan_name, kind, starts_on, ends_on, price_inr, payment_id,
                                       created_at, bonus_label)
            values (:t, :u, :p, :n, :k, :s, :e, :pr, :pay, :at, :bl)
        """), {"t": t, "u": m["id"], "p": p["id"], "n": p["name"], "k": p["kind"], "s": d,
               "e": period_end(d, p, p["bonus_months"]), "pr": price, "pay": pay, "at": paid_at,
               "bl": bonus_text(p["bonus_months"], 0)})
        issue_invoice(db, t, pay)

    active = [m for m in members if db.execute(text("""
        select 1 from subscriptions where user_id = :u and kind = 'membership' and :d between starts_on and ends_on
    """), {"u": m["id"], "d": today}).first()]

    visit_rows, workout_rows, store_rows = [], [], []
    step("Payments done. Adding 60 days of check-ins and workouts…")
    # Attendance for the last 60 days: morning and evening peaks, weekdays busier.
    for m in active:
        habit = 0.95 if rnd.random() < 0.18 else rnd.uniform(0.25, 0.85)  # a few very regular members
        slot = rnd.choice([6, 6, 7, 7, 8, 9, 17, 18, 18, 19, 19, 20, 21])
        st = Streak()
        for back in range(60, -1, -1):
            d = today - timedelta(days=back)
            if d < m["joined"]:
                continue
            p = habit * (0.55 if d.weekday() == 6 else 1.0)
            if rnd.random() > p:
                continue
            h = max(5, min(22, slot + rnd.choice([-1, 0, 0, 0, 1])))
            entered = at(d, h, rnd.randint(0, 59))
            stay = rnd.randint(40, 95)
            inside_now = back == 0 and entered < datetime.now(IST) < entered + timedelta(minutes=stay)
            if back == 0 and entered > datetime.now(IST):
                continue
            left = None if inside_now else entered + timedelta(minutes=stay)
            app_min = min(stay, rnd.randint(10, 60))
            qualified = app_min >= 15 and rnd.random() < 0.8
            visit_rows.append({"t": t, "u": m["id"], "d": d, "e": entered, "ls": left or datetime.now(IST), "l": left, "a": app_min * 60, "q": qualified})
            for _ in range(rnd.randint(2, 5) if qualified else rnd.randint(0, 2)):
                workout_rows.append({"t": t, "u": m["id"], "d": d, "k": rnd.choice(["strength", "strength", "cardio", "hiit"]), "mi": rnd.randint(8, 25), "c": entered})
            if qualified:
                st = count_day(st, d, rest=2)
        if st.last:
            save_streak(db, t, m["id"], st)

    # Sent in batches: one round trip per few hundred rows instead of one per row (matters over the internet).
    if visit_rows:
        db.execute(text("""
            insert into attendance_sessions (tenant_id, user_id, session_date, entered_at, last_seen_at, left_at, app_seconds, qualified)
            values (:t, :u, :d, :e, :ls, :l, :a, :q)
        """), visit_rows)
    if workout_rows:
        db.execute(text("""insert into workout_logs (tenant_id, user_id, session_date, kind, minutes, created_at)
                           values (:t, :u, :d, :k, :mi, :c)"""), workout_rows)

    step("Adding trainer shifts…")
    # Trainer shifts for the last 30 days, one trainer on shift now.
    for idx, tr in enumerate(trainers):
        for back in range(30, 0, -1):
            d = today - timedelta(days=back)
            if d.weekday() == 6 and idx != 2:
                continue
            start = at(d, [6, 14, 7][idx], rnd.randint(0, 20))
            db.execute(text("insert into trainer_shifts (tenant_id, trainer_id, clock_in, clock_out) values (:t, :tr, :i, :o)"),
                       {"t": t, "tr": tr, "i": start, "o": start + timedelta(hours=8, minutes=rnd.randint(-20, 40))})
    db.execute(text("insert into trainer_shifts (tenant_id, trainer_id, clock_in) values (:t, :tr, now() - interval '2 hours')"),
               {"t": t, "tr": trainers[0]})

    step("Adding the fridge store and sales…")
    # Fridge store with 30 days of sales.
    items = []
    for name, cat, price in STORE:
        items.append(dict(db.execute(text("""insert into inventory_items (tenant_id, name, category, price_inr, stock)
            values (:t, :n, :c, :p, :s) returning id, name, price_inr"""), {"t": t, "n": name, "c": cat, "p": price, "s": rnd.randint(4, 40)}).mappings().first()))
    for back in range(30, -1, -1):
        d = today - timedelta(days=back)
        for _ in range(rnd.randint(3, 12)):
            m = rnd.choice(active)
            picks = rnd.sample(items, rnd.randint(1, 2))
            lines = [{"item_id": str(i["id"]), "name": i["name"], "qty": rnd.randint(1, 2), "unit_price_inr": i["price_inr"]} for i in picks]
            total = sum(l["qty"] * l["unit_price_inr"] for l in lines)
            when = at(d, rnd.choice([7, 8, 9, 19, 20]), rnd.randint(0, 59))
            if when > datetime.now(IST):
                continue
            store_rows.append({"t": t, "u": m["id"], "a": total * 100, "i": json.dumps(lines), "o": f"order_demo_{uuid.uuid4().hex[:16]}",
                               "p": f"pay_demo_{uuid.uuid4().hex[:16]}", "w": when})
    if store_rows:
        db.execute(text("""
            insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, items, description,
                                  razorpay_order_id, razorpay_payment_id, created_at, paid_at)
            values (:t, :u, 'fridge', 'razorpay', 'paid', :a, cast(:i as jsonb), 'Fridge store', :o, :p, :w, :w)
        """), store_rows)

    step("Adding coaching plans, check-ins and messages…")
    # Coaching: assign clients, profiles, plans, check-ins and messages.
    coached = rnd.sample(active, min(24, len(active)))
    for i, m in enumerate(coached):
        tr = trainers[i % 2]
        db.execute(text("insert into coach_assignments (member_id, tenant_id, trainer_id) values (:m, :t, :tr)"), {"m": m["id"], "t": t, "tr": tr})
        prof = {"age": rnd.randint(19, 52), "sex": rnd.choice(["female", "male"]), "height_cm": rnd.randint(152, 186),
                "weight_kg": rnd.randint(52, 98), "goal": rnd.choice(["lose_fat", "lose_fat", "build_muscle", "get_stronger", "stay_fit"]),
                "experience": rnd.choice(["beginner", "beginner", "intermediate", "advanced"]), "days_per_week": rnd.choice([3, 3, 4, 5]),
                "diet": rnd.choice(["veg", "veg", "eggetarian", "non_veg", "non_veg", "jain", "vegan"]),
                "conditions": rnd.choice([[], [], [], [], ["thyroid"], ["high_bp"]]), "pains": rnd.choice([[], [], [], ["knee"], ["lower_back"]])}
        db.execute(text("""
            insert into member_profiles (user_id, tenant_id, age, sex, height_cm, weight_kg, goal, experience, days_per_week, diet, conditions, pains)
            values (:u, :t, :age, :sex, :height_cm, :weight_kg, :goal, :experience, :days_per_week, :diet, :conditions, :pains)
        """), {"u": m["id"], "t": t, **prof})
        plan, flags, engine = generate(prof)
        flagged = bool(flags)
        create_plan(db, t, m["id"], plan, flags, engine=engine, source="autopilot", send=not flagged or i % 3 == 0,
                    sent_by=tr if flagged else None, today=today - timedelta(days=rnd.randint(0, 20)))
        w = float(prof["weight_kg"])
        for k in range(rnd.randint(2, 8), 0, -1):
            wk = week_start(today) - timedelta(weeks=k - 1)
            w += rnd.uniform(-0.8, 0.3) if prof["goal"] == "lose_fat" else rnd.uniform(-0.2, 0.4)
            replied = k > 1 or rnd.random() < 0.4
            db.execute(text("""
                insert into checkins (tenant_id, user_id, week_of, weight_kg, workouts_done, workouts_planned, note, replied_at, replied_by, created_at)
                values (:t, :u, :w, :kg, :d, :p, :n, :r, :rb, :c)
            """), {"t": t, "u": m["id"], "w": wk, "kg": round(w, 1), "d": rnd.randint(1, prof["days_per_week"]), "p": prof["days_per_week"],
                   "n": rnd.choice(["", "", "Felt strong this week", "Missed Thursday, work travel", "Knees felt better", "Sleep was poor"]),
                   "r": at(wk + timedelta(days=1), 10) if replied else None, "rb": tr if replied else None, "c": at(wk, 21)})
        if rnd.random() < 0.5:
            q = rnd.choice(["Can I swap rice for roti at lunch?", "Can I move Thursday legs to Friday?", "Is black coffee okay before training?",
                            "How much water should I drink?", "My lower back is sore after deadlifts, what should I do?"])
            db.execute(text("""insert into messages (tenant_id, member_id, sender_id, sender_kind, body, created_at, read_by_member_at)
                               values (:t, :m, :m, 'member', :b, now() - make_interval(hours => :h), now())"""),
                       {"t": t, "m": m["id"], "b": q, "h": rnd.randint(1, 30)})

    step("Adding the demo member…")
    # A known demo member for walkthroughs: always active, coached by Tara, with a plan.
    if args.member_phone:
        from app.common import normalise_phone

        demo_phone = normalise_phone(args.member_phone)
    else:
        demo_phone = "9812377788"
    if demo_phone in used_phones:
        raise SystemExit("That phone number clashed with a random demo member. Run again with --seed 8.")
    demo = person("member", "Priya Iyer", phone=demo_phone, secret=pin_hash, joined=today - timedelta(days=50), code=f"C{args.members + 1:03d}")
    # Only the demo member can get WhatsApp messages: the other demo members have made-up numbers that
    # could belong to real people. Opted in only when the number is yours (--member-phone).
    db.execute(text("update users set whatsapp_opt_in = :w where id = :u"), {"w": bool(args.member_phone), "u": demo})
    db.execute(text("update tenants set next_member_no = :n where id = :t"), {"n": args.members + 2, "t": t})
    pay = str(db.execute(text("""
        insert into payments (tenant_id, user_id, purpose, method, status, amount_paise, plan_id, description, recorded_by, paid_at, created_at)
        values (:t, :u, 'membership', 'upi', 'paid', 400000, :p, 'Quarterly (3 months)', :by, :at, :at) returning id
    """), {"t": t, "u": demo, "p": plans["Quarterly"]["id"], "by": owner, "at": at(today - timedelta(days=50), 8)}).scalar())
    db.execute(text("""insert into subscriptions (tenant_id, user_id, plan_id, plan_name, kind, starts_on, ends_on, price_inr, payment_id)
                       values (:t, :u, :p, 'Quarterly', 'membership', :s, :e, 4000, :pay)"""),
               {"t": t, "u": demo, "p": plans["Quarterly"]["id"], "s": today - timedelta(days=50), "e": today + timedelta(days=39), "pay": pay})
    issue_invoice(db, t, pay)
    db.execute(text("insert into coach_assignments (member_id, tenant_id, trainer_id) values (:m, :t, :tr)"), {"m": demo, "t": t, "tr": trainers[0]})
    step("Personal records, a monthly challenge, XP and badges…")
    month_start = today.replace(day=1)
    month_end = ((month_start + timedelta(days=32)).replace(day=1)) - timedelta(days=1)
    db.execute(text("""insert into challenges (tenant_id, name, kind, target, starts_on, ends_on, reward_text)
                       values (:t, :n, 'counted_days', 16, :s, :e, 'A free protein shake')"""),
               {"t": t, "n": f"16 workouts in {month_start:%B}", "s": month_start, "e": month_end})
    lifts = {"squat": (40, 140), "bench": (30, 110), "deadlift": (50, 180), "pullups": (2, 20), "run_5k": (1380, 2100)}
    for m in rnd.sample(active, min(45, len(active))):
        for ex in rnd.sample(list(lifts), 2):
            lo, hi = lifts[ex]
            v = rnd.uniform(lo, hi)
            for k in range(rnd.randint(1, 3)):  # oldest first, each a little better
                if ex == "run_5k":
                    val = round(v * 0.97 ** k)
                elif ex == "pullups":
                    val = round(v) + k
                else:
                    val = round(v * 1.05 ** k / 2.5) * 2.5
                record_pr(db, t, m["id"], ex, val, None, today - timedelta(days=40 - 12 * k), "", trainers[0])
    for m in rnd.sample(active, 6):
        db.execute(text("update users set leaderboard = 'hidden' where id = :u"), {"u": m["id"]})
    db.execute(text("""
        insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
        select tenant_id, user_id, 'visit', session_date::text, 10, entered_at from attendance_sessions where tenant_id = :t
        union all
        select tenant_id, user_id, 'counted_day', session_date::text, 15, entered_at from attendance_sessions where tenant_id = :t and qualified
        union all
        select tenant_id, user_id, 'checkin', week_of::text, 20, created_at from checkins where tenant_id = :t
        union all
        select tenant_id, user_id, 'renewal', id::text, 50, paid_at from payments
          where tenant_id = :t and status = 'paid' and purpose in ('membership', 'pt') and user_id is not null
        on conflict do nothing
    """), {"t": t})
    for m in active:
        award_badges(db, t, m["id"], "Asia/Kolkata")
        award_rewards(db, t, m["id"], today)
        check_challenges(db, t, m["id"], today)
    db.commit()
    db.close()

    print(f"""
Demo gym ready: {args.name}
  Gym code ......... {args.code}
  Owner ............ {args.owner_email} / {args.owner_password}
  Trainer .......... tara@{args.code}.in / {trainer_pw}
  Member ........... {demo_phone} / PIN 2580  (Priya Iyer; she answers the questionnaire on first sign-in)
  WhatsApp ......... {'messages for the demo member go to ' + demo_phone if args.member_phone else 'off for demo members (add --member-phone <your number> to receive them)'}
  Members created .. {len(members) + 1}, active now: {len(active) + 1}
""")


if __name__ == "__main__":
    main()
