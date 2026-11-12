# Veltrix

Gym management for Indian gyms: packages and offers, memberships and renewals, GST invoices, WhatsApp welcome and renewal reminders, geofenced check-ins and streaks,
trainer shifts, a shop (fridge, supplements, cafe, marketplace) run on member requests, a UPI scanner for paying the gym, and coaching (plans, weekly check-ins, chat), with an owner dashboard.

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
├── frontend/    React 18 + Vite + Recharts               → Vercel or Cloudflare Pages
└── .github/workflows/       CI (tests + build) and the free-tier keep-alive ping
```

## Who uses it

| Role | Signs in with | Sees |
|---|---|---|
| Veltrix team (you) | email + password at `/platform/login` | every gym; onboard, pause, notes |
| Gym owner | gym code + email + password | dashboard, members, billing, coaching, floor, store, settings |
| Trainer | gym code + email + password | dashboard without money, every member, renewals, check-ins and streaks, coaching for any member (or just their clients), shift clock-in |
| Member | gym code + mobile number + 4–6 digit PIN | streak and check-in, plan, progress, messages, account |

Members join themselves from the gym's link (`/join/<gym-code>`) or are added at the front desk.

## Free and Pro

Each gym is on a tier you set in the platform console (Gyms → click a gym). New gyms default to a 14-day
Pro trial and drop to Free automatically when it ends. The server enforces it (`app/tiers.py`).

| | Free | Pro |
|---|---|---|
| Members, renewals, WhatsApp reminders, payments, GST invoices | ✓ | ✓ |
| Check-ins, streaks, trainer shifts, store, PT session logs | ✓ | ✓ |
| Dashboard numbers, revenue and check-in charts | ✓ | ✓ |
| Workout plan | Starter template | Personalised (Gemini AI, or rules if AI unavailable) with calorie and protein targets |
| Indian meal plans, plan PDF | | ✓ |
| Coach review, weekly check-ins, chat, coach Today | | ✓ |
| Contest prep | | ✓ |
| All dashboard charts, click-through details, CSV export | | ✓ |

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
- **Plans:** Free gyms get a starter template. Pro gyms get Gemini plans when `GEMINI_API_KEY` is set: the
  calorie and protein numbers come from the rules engine, Gemini picks exercises and meals, and its answer
  is checked (day count, diet rules, calorie totals). Any failure, timeout or rate limit falls back to the
  rules engine. Pain or a health condition holds a Pro plan for a coach. Only the anonymous profile is sent.
- **Packages and offers:** packages last calendar months (or days) and can include free months and
  benefits. One time-limited offer (extra months/days, % or ₹ off) can apply per payment. What was sold is
  frozen on the payment, so ending an offer never changes past sales.
- **WhatsApp (Pro):** approved templates through Meta's Cloud API: welcome on joining, and one reminder
  per membership end date, sent by the daily GitHub job (`/jobs/daily`, protected by `JOBS_SECRET`).
  Only members who opted in are messaged; every attempt is logged.
- **Streaks:** a day counts when the member spends 15 minutes in the app at the gym and logs 4 workouts
  (or 30 minutes of cardio). In any 7 days, up to `streak_rest_days` (per gym, default 2) may be missed, on
  any days; a freeze (1 per 14 counted days, 2 max) covers one more. Rules in `backend/app/services/streaks.py`.
- **Badges and rewards:** badges in `services/gamification.py`; owner-set rewards (streak or visits) are
  earned once per streak and handed over by staff. Every gym starts with a 90-day free store item.
- **Trainers vs owners:** trainers see members, charts and payment methods by count, never amounts,
  payments, invoices or account controls. They onboard clients (photo, measurements, profile) and can take
  the first membership payment; other payments and desk store sales are owner-only.
- **Levels, records, challenges:** `services/levels.py` (XP once per event via `xp_events`, levels, PR rules where lower is
  better for runs, challenge completion). Leaderboard and TV show first names only and skip members who opted out.
  The trainer scorecard is `/coach/scorecard`.
- **Photos:** resized in the browser to 480 px JPEG (~40 KB), stored in Postgres, served only to the gym's
  staff and the member. The app's install link uses a per-gym manifest (`/auth/gym/<code>/manifest.webmanifest`).
- **Look and branding:** a gym's colour scheme (8 presets or two custom colours) can be changed only by the Veltrix team
  (gym page, Details and branding); owners and staff can only switch light or dark. Owners upload the gym logo in
  Settings; it shows with the gym name on sign-in, the menu, the mobile top bar and invoices. Veltrix's own marks (tab
  icon, sign-in corner mark, "(c) 2026 Veltrix" under the profile card) are fixed. Colours are CSS variables (`--a`, `--b`,
  `--c`) in `frontend/src/lib/theme.jsx`; preset keys match `backend/app/themes.py`.
- **Add-ons and GST:** PT and activities (Zumba, swimming, MMA...) are packages with their own price and GST rate and need an
  active membership. Prices include GST; the rate is frozen on the invoice. No GSTIN means no tax on receipts.
- **Gym lifecycle:** trial, subscribed, suspended or closed, set by the Veltrix team (gym page, Trial and billing). Features can be
  switched on or off per gym (gym page, Features); the server enforces it. Suspending signs everyone out at once.
- **Veltrix console:** Overview (paid, on trial, really using), Gyms (by status), per-gym Tracker (usage, speed, errors, payments,
  logs), Monitoring (uptime, security events) and Security (two-step sign-in with an authenticator app).
- **Simple screens:** members aged 40+ (or who choose it in Account) get Home, My plan and Account only, with larger text and
  plans in plain sentences.
- **Erasing a member:** owner, then member, then Erase data. Personal and health data go; payments and invoices stay.
- **Online payments:** confirmed only by the signed Razorpay webhook. If stock ran out, the payment is
  refunded automatically.

Deployment: see [DEPLOY.md](DEPLOY.md). Documentation: `docs/` (technical) and `docs/legal/` (templates a lawyer must review).
