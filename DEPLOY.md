# Deploying Veltrix (free tiers)

About 45 minutes the first time. Do the steps in order. Everything here works on free plans; the
"After the advance payment" section lists what to upgrade.

## 0. Before anything: rotate the leaked secrets

The old Gemini chat contains the old Supabase password, Razorpay keys, webhook secret, Gemini key and app
secret in plain text. Don't reuse any of them.

- **Razorpay:** Dashboard → Account & Settings → API Keys → regenerate the test key. Delete the old webhook.
- **Gemini:** Google AI Studio → API keys → delete the old key.
- **Supabase:** you'll use a brand-new project below, so the old password stops mattering. Pause or delete
  the old project once you no longer need anything from it.

## 1. Put the code on GitHub

```bash
cd veltrix
git remote add origin https://github.com/<you>/veltrix.git
git push -u origin main
```

Keep the repository **private**.

## 2. Database: a fresh Supabase project

1. supabase.com → New project. Region: **Mumbai (ap-south-1)**. Generate a strong database password and
   save it in a password manager.
2. When it's ready: **Connect** (top bar) → **Transaction pooler**. Copy the URI. It looks like
   `postgresql://postgres.<ref>:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres`.
   Put your password in place of `[YOUR-PASSWORD]`.

You don't run any SQL by hand. The app creates and upgrades its tables on startup and locks the tables
against Supabase's public REST API.

## 3. Backend on Render

1. render.com → **New → Blueprint** → pick the GitHub repo. Render reads `render.yaml`.
2. Fill in the values it asks for:
   - `DATABASE_URL`: the Supabase URI from step 2.
   - `FRONTEND_ORIGINS` and `PUBLIC_APP_URL`: put `https://veltrix.vercel.app` for now. You'll correct it
     in step 4.
   - Razorpay values: leave empty.
3. Click **Apply**. The first deploy takes 3 to 5 minutes.
4. Open **Environment** on the service and copy `DATA_SECRET` into your password manager.
   **If this value is ever lost or changed, members can't sign in.**
5. Check `https://<your-service>.onrender.com/ready` returns `{"status":"ready"}`.

## 4. Frontend on Vercel

1. vercel.com → **Add New → Project** → import the repo.
2. **Root Directory:** `frontend`. Framework: Vite (auto-detected).
3. **Environment variable:** `VITE_API_URL` = `https://<your-service>.onrender.com` (no trailing slash).
4. Deploy. Note the URL, e.g. `https://veltrix-abc.vercel.app`.
5. Back on Render, set `FRONTEND_ORIGINS` and `PUBLIC_APP_URL` to that exact URL and save (Render redeploys).

## 5. Create your platform account and the first gym

In Render: open the service → **Shell**:

```bash
python -m scripts.create_platform_admin --email you@yourdomain.in --name "Your Name"
```

It asks for a password (12+ characters). Then sign in at `https://<your-app>/platform/login` and use
**Onboard a gym** to create the client's gym and owner account. Send the owner the details it shows.

For a sales demo, create a demo gym with a year of realistic history instead:

```bash
python -m scripts.seed_demo --code demo --owner-email owner@demo.in --owner-password "pick-a-demo-password"
```

## 6. Keep the free tiers awake

Render's free plan sleeps after 15 idle minutes (the next visitor waits about 50 seconds). Supabase's free
plan pauses after a week without activity.

1. GitHub repo → Settings → Secrets and variables → Actions → **New repository secret**:
   `BACKEND_URL` = `https://<your-service>.onrender.com`.
2. Actions tab → **Keep alive** → **Run workflow** once to check it works. After that it runs every 10
   minutes from early morning to past midnight IST.

GitHub can delay scheduled runs by a few minutes, so open the app 2 minutes before any demo anyway.

## 7. Demo-day checklist

- [ ] The day before: refresh the demo data so check-ins and dates are current:
      `python -m scripts.seed_demo --code demo --reset --owner-email owner@demo.in --owner-password "..."`
- [ ] Two minutes before: open the app and sign in once (wakes the server).
- [ ] On your phone, open `https://<your-app>/g/demo` and add it to the home screen. It installs like an app.
- [ ] To show check-in live, set the demo gym's location to where you'll be (Settings → Location → Use my location).
- [ ] Suggested walk-through:
  1. Owner dashboard, then click a revenue bar.
  2. Members, then Renewal reminders and the WhatsApp button.
  3. Record a payment and open the GST invoice.
  4. On a phone, join from the link, answer the questions and get the plan.
  5. Check in, then trainer Today, review a flagged plan, edit it and send it.

## After the advance payment

| Upgrade | Why | Cost (approx.) |
|---|---|---|
| Render **Starter** | No sleeping, faster responses. Then delete `keepalive.yml`. | $7/month |
| Supabase **Pro** | Daily backups with 7-day restore, no pausing | $25/month |
| Razorpay **live keys** | Online renewals and store payments | 2% per transaction |
| Custom domain | e.g. `app.veltrix.in` on Vercel; update `FRONTEND_ORIGINS` and `PUBLIC_APP_URL` | domain fee |

### Switching on online payments (Razorpay)

1. Razorpay → API Keys → generate keys (test first, live after KYC).
2. Razorpay → Webhooks → Add: URL `https://<your-service>.onrender.com/payments/webhook`, a random secret,
   event **payment.captured**.
3. On Render set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`.
4. Members then see **Pay** buttons in Account and the store. Test one payment in test mode end to end.

## When something goes wrong

- **"Can't reach Veltrix"** in the app: the server is waking up. Wait a minute. If it persists, check
  Render → Logs.
- **Every request fails in the browser console with a CORS error:** `FRONTEND_ORIGINS` on Render doesn't
  exactly match the Vercel URL (check `https`, and make sure there's no trailing slash).
- **An error message with a "Reference" code:** search that code in Render → Logs to find the exact failure.
- **Supabase paused:** Supabase dashboard → Restore project, then check the keep-alive secret.
