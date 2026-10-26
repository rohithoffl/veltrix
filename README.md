# Veltrix

Multi-tenant gym management: members, trainers and admins in one app.

- **Members:** membership renewal via Razorpay, Fridge Store checkout, geofenced check-in, app-time tracking, workout logs and a daily streak.
- **Trainers:** geofenced clock-in/out, assigned PT clients, session logs.
- **Admins:** members and staff, membership grants, daily attendance, fridge inventory, gym geofence, PT assignments.

```
Veltrix/
├── backend/    FastAPI + SQLAlchemy + Postgres (Supabase)  → Render
└── frontend/   React + Vite                                 → Vercel
```

## Security first

If you pasted any real keys into a chat or a log, **rotate them before deploying**: the Supabase database password, the Razorpay key secret, the Razorpay webhook secret, and any Gemini/AI API key. Never commit `.env` files.

---

## 1. Database (Supabase)

1. Create a Supabase project.
2. Go to **Project Settings → Database → Connection string → Transaction pooler** (port `6543`).
3. Copy it. It looks like `postgresql://postgres.<ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:6543/postgres`.
4. The app creates its tables automatically on startup, so you don't need to run SQL by hand.

## 2. Backend (Render)

Local setup (optional):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # then fill in the values
uvicorn app.main:app --reload
```

Create the first gym and its admin (run once, locally or from Render's shell):

```bash
python seed.py --gym-name "Iron Gym" --admin-name "Owner" \
  --email owner@yourgym.com --password "a-strong-password" --membership-price 1500
```

The script prints the **Gym ID**. Members sign in with that ID, their email and their password.

Render setup:

- **Root directory:** `backend`
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Environment variables:**

| Name | Value |
|---|---|
| `DATABASE_URL` | Supabase transaction pooler URL (port 6543) |
| `SECRET_KEY` | A long random string (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) |
| `TOKEN_HOURS` | `12` (optional) |
| `FRONTEND_ORIGINS` | Your Vercel URL, e.g. `https://veltrix.vercel.app` (comma-separated for several) |
| `GYM_TIMEZONE` | `Asia/Kolkata` (optional, the default) |
| `RAZORPAY_KEY_ID` | From Razorpay dashboard (live or test) |
| `RAZORPAY_KEY_SECRET` | From Razorpay dashboard |
| `RAZORPAY_WEBHOOK_SECRET` | Set when you create the webhook in step 4 |

Check it at `https://<your-backend>.onrender.com/health`, which should return `{"status":"ok"}`.

## 3. Frontend (Vercel)

- **Root directory:** `frontend`
- **Build command:** `npm run build`
- **Output directory:** `dist`
- **Environment variable:** `VITE_API_URL` = `https://<your-backend>.onrender.com`

Then set `FRONTEND_ORIGINS` on Render to the exact Vercel URL and redeploy the backend, or the browser will block requests (CORS).

## 4. Razorpay webhook

Payments are confirmed server-side by webhook, so this step is required for memberships and fridge orders to complete.

1. Razorpay dashboard → **Settings → Webhooks → Add new webhook**.
2. URL: `https://<your-backend>.onrender.com/payments/webhook`
3. Secret: a random string. Put the same value in Render as `RAZORPAY_WEBHOOK_SECRET`.
4. Events: tick **payment.captured**.

## Local frontend development

```bash
cd frontend
cp .env.example .env     # VITE_API_URL=http://localhost:8000
npm install
npm run dev              # http://localhost:5173
```

Add `http://localhost:5173` to `FRONTEND_ORIGINS` in the backend `.env`.

---

## How the key rules work

- **Tenancy:** every table has `tenant_id`, and every query filters on the logged-in user's tenant. Users from one gym can't see another gym's data.
- **Pricing:** the browser sends only item IDs and quantities. Prices come from the database, so a client can't change them.
- **Stock:** checked and decremented atomically when the payment is confirmed. If two people buy the last item, the second order is saved with status `paid_stock_issue` in the `orders` table. Nothing is refunded automatically, so refund it from the Razorpay dashboard.
- **Webhooks:** the signature is verified against the raw body, and each order is processed once.
- **Attendance:** check-in and trainer clock-in require the device to be inside the gym circle (haversine distance). While checked in, the app pings about once a minute. Each ping credits at most 120 seconds, so leaving the page open doesn't inflate time.
- **Streak:** a day counts when the member has at least 15 minutes of app time inside the gym and either 4 workouts or 30 minutes of cardio/HIIT.

## Notes and limits

- Location needs HTTPS (Vercel and Render provide it) and the user's permission.
- Phone GPS can be off by tens of metres. Use a radius of at least 50 m.
- Pings only run while the tab is visible. Keep the page open during training.
- Payment and refund flows should be tested end-to-end in Razorpay **test mode** before going live.
