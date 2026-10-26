# Veltrix

Gym management for Indian gyms: memberships and renewals, GST invoices, geofenced check-ins and streaks,
trainer shifts, a fridge store, and coaching (plans, weekly check-ins, chat), with an owner dashboard.

```
veltrix/
├── backend/     FastAPI + PostgreSQL (Supabase)          → Render
│   ├── app/
│   │   ├── migrations/      versioned SQL, applied on startup
│   │   ├── routers/         one file per area (auth, members, billing, dashboard, coaching, …)
│   │   ├── services/        billing, PDFs, Razorpay, coaching logic
│   │   └── plan_engine/     rule-based training and meal plans (AI engine can plug in later)
│   ├── scripts/             create_platform_admin, seed_demo
│   └── tests/               pytest suite, runs against real Postgres
├── frontend/    React 18 + Vite + Recharts               → Vercel
└── .github/workflows/       CI (tests + build) and the free-tier keep-alive ping
```

## Who uses it

| Role | Signs in with | Sees |
|---|---|---|
| Veltrix team (you) | email + password at `/platform/login` | every gym; onboard, pause, notes |
| Gym owner | gym code + email + password | dashboard, members, billing, coaching, floor, store, settings |
| Trainer | gym code + email + password | today's coaching queue, their clients, shift clock-in |
| Member | gym code + mobile number + 4–6 digit PIN | streak and check-in, plan, progress, messages, account |

Members join themselves from the gym's link (`/join/<gym-code>`) or are added at the front desk.

## Run it locally

Needs Python 3.12, Node 20 and PostgreSQL 16.

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                     # set DATABASE_URL
uvicorn app.main:app --reload                            # http://localhost:8000/docs
python -m scripts.seed_demo                              # demo gym "demo" with a year of history
python -m scripts.create_platform_admin --email you@example.com --name "You"

# frontend
cd ../frontend
cp .env.example .env                                     # VITE_API_URL=http://localhost:8000
npm install
npm run dev                                              # http://localhost:5173
```

Demo sign-ins after `seed_demo`: owner `owner@demo.in` / `demo-owner-2026`, trainer `tara@demo.in` /
`demo-trainer-2026`, member `9812377788` / PIN `2580`. Gym code `demo`.

## Tests

```bash
cd backend
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/veltrix_test python -m pytest
```

The suite creates a fresh database each run and covers auth and throttling, tenant isolation, billing
and GST, invoices, the Razorpay webhook (signatures, duplicates, stock shortfall), attendance and
streak anti-cheat rules, shifts, coaching and the dashboard. CI runs it on every push.

## How the important rules work

- **Tenancy:** every table carries `tenant_id`, taken from the signed-in account, never from the request.
- **Sessions:** every request re-reads the account, so deactivating someone, resetting a PIN or changing a
  role takes effect immediately.
- **Sign-in throttling:** 5 failures per account or 30 per network in 15 minutes locks sign-in for 15 minutes.
- **Phone numbers:** stored as a keyed hash (for sign-in) plus an encrypted copy (for the owner's reminders).
  `DATA_SECRET` is the key. Lose or change it and members can't sign in.
- **Money:** stored in paise. Prices always come from the database. Invoices are numbered per gym per
  financial year (`ITF/2026-27/0001`). Gyms without a GSTIN issue receipts without GST.
- **Streaks:** app time is measured by the server between heartbeats (capped at 2 minutes each), so it
  can't be inflated. Logged workout minutes can't exceed time since check-in, and workouts under 5 minutes
  don't count.
- **Plans:** the rule engine builds training and Indian meal plans. Any pain or health condition holds the
  plan for a coach to review. Set `PLAN_ENGINE=ai` later once an AI engine is added.
- **Online payments:** confirmed only by the signed Razorpay webhook. If stock ran out, the payment is
  refunded automatically.

Deployment: see [DEPLOY.md](DEPLOY.md).
