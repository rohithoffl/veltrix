# Taking Veltrix live (free tiers, step by step)

Budget about 2 hours the first time. Do the parts in order; each one ends with a check so you know it
worked before moving on. Everything here is free. Upgrades come after the client's advance payment
(last section).

**What goes where**

```
Members' phones / owner's laptop
          │
          ▼
  Vercel  (frontend: the app people open)      https://<your-app>.vercel.app
          │  calls
          ▼
  Render  (backend API)                          https://veltrix-api-xxxx.onrender.com
          │  stores data in             │  asks for plans          │  takes payments
          ▼                             ▼                          ▼
  Supabase (PostgreSQL)          Google Gemini (free key)    Razorpay (test mode)
```

You do **not** need ngrok. Render gives the backend a public HTTPS address, which is all Razorpay's
webhook needs. ngrok is only for testing webhooks against your own laptop.

You don't need new accounts on these sites, only new **projects**. If you want Veltrix kept separate
from your personal and work accounts (useful if you ever sell the product or hire someone), create one
Google account such as `veltrix.app@gmail.com` first and use "Sign in with Google" everywhere below.

---

## Part 0. Clean up the old IronOS setup (10 min)

The old Gemini chat leaked these keys. Retire them so nobody can use them.

1. **Razorpay** (dashboard.razorpay.com): turn on **Test Mode** (toggle at the top) → **Account &
   Settings** → **API Keys** → **Regenerate Test Key**. Then **Webhooks** → delete the old IronOS webhook.
2. **Google AI Studio** (aistudio.google.com) → **API keys** → delete the old key.
3. **Render** (dashboard.render.com) → the old `ironos-backend` service → **Settings** → bottom →
   **Delete Web Service**. (Free plans share 750 hours a month; an old service would eat into them.)
4. **Supabase**: open the old IronOS project → **Project Settings** → **General** → **Pause project**.
   The free plan allows 2 active projects, so pausing frees a slot.
5. **Vercel**: old `gym-frontend` project → **Settings** → **Delete Project** (optional, it costs nothing).

✅ Check: nothing from IronOS is still running.

---

## Part 1. Your laptop (15 min)

You'll use your laptop for two things: pushing code to GitHub and loading the demo gym.

1. Install **Git**: git-scm.com/download/win → run the installer with default options.
2. Install **Python 3.12** (not 3.13 or 3.14; some packages Veltrix uses don't support the newest
   versions on Windows yet): python.org/downloads/release → pick the latest **3.12.x** Windows
   installer → tick **Add python.exe to PATH** → Install.
3. Unzip `Veltrix_v4.zip` to `D:\Veltrix` (so you have `D:\Veltrix\veltrix\backend`, `...\frontend`).
4. Open **PowerShell** and check:

   ```powershell
   git --version
   py -3.12 --version
   ```

5. Generate two secrets. Run this **twice** and save each result in a password manager (Bitwarden,
   Google Password Manager, etc.), labelled `SECRET_KEY` and `DATA_SECRET`:

   ```powershell
   py -3.12 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   > `DATA_SECRET` encrypts members' phone numbers. **If you lose or change it, no member can sign in.**
   > Keep it safe, and never paste it into chats.

6. Also decide your Veltrix team login: an email and a password of 12+ characters. Save it too.

✅ Check: both commands print versions, and you have 3 things saved (SECRET_KEY, DATA_SECRET, team login).

---

## Part 2. Code on GitHub (10 min)

1. github.com → **New repository** → name `veltrix` → **Private** → don't add a README → **Create**.
2. In PowerShell:

   ```powershell
   cd D:\Veltrix\veltrix
   git remote remove origin 2>$null
   git remote add origin https://github.com/<your-username>/veltrix.git
   git branch -M main
   git push -u origin main
   ```

   A browser window asks you to sign in to GitHub the first time.

✅ Check: the repo page on GitHub shows `backend`, `frontend`, `render.yaml` and the **Actions** tab shows
a "CI" run going green in a few minutes (that's the 60 automated tests).

---

## Part 3. Database: new Supabase project (10 min)

1. supabase.com → **New project**.
   - Name: `veltrix`
   - Database password: click **Generate a password** → **copy it into your password manager now**.
   - Region: **South Asia (Mumbai)**
   - Click **Create new project** and wait about 2 minutes.
2. Click **Connect** (top of the project page) → **Transaction pooler** tab → copy the URI. It looks like:

   ```
   postgresql://postgres.abcdefgh:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres
   ```

3. Replace `[YOUR-PASSWORD]` (including the brackets) with the database password. If the password has
   `@`, `#`, `/` or `%` in it, generate a new one without them; those characters break the URI.
4. Save the finished URI in your password manager as `DATABASE_URL`.

You never run SQL by hand. The backend creates all tables on its first start and locks them against
Supabase's public API.

✅ Check: the project shows as healthy (green) in Supabase.

---

## Part 4. Free AI key: Google Gemini (5 min)

1. aistudio.google.com → sign in → **Get API key** → **Create API key** → **Create API key in new
   project**. Copy it into your password manager as `GEMINI_API_KEY`.
2. Check the model name: in AI Studio, open the model picker at the top right of a new chat. Find a
   **Flash-Lite** model (Veltrix defaults to `gemini-3.5-flash-lite`). If that exact name isn't listed,
   note the Flash-Lite name you do see; you'll put it in `GEMINI_MODEL` in Part 5.

Good to know about the free key:
- Flash-Lite allows a few hundred plans a day on the free tier; Flash allows far fewer. If the limit is
  hit, Veltrix quietly uses its built-in rules engine instead. Members still get a plan.
- Google may use free-tier requests to improve its products. Veltrix only sends the anonymous profile
  (age, height, weight, goal, diet, any pain or condition), never names, phone numbers or the gym.
  Move to the paid tier once the client pays.
- Only **Pro** gyms use Gemini. Free gyms get the starter plan.

✅ Check: you have the key saved.

---

## Part 5. Backend on Render (15 min)

1. dashboard.render.com → **New** → **Blueprint** → connect GitHub if asked → pick the `veltrix` repo →
   **Connect**.
2. Render reads `render.yaml` and asks for values. Fill them in:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the Supabase URI from Part 3 |
   | `DATA_SECRET` | from Part 1 |
   | `FRONTEND_ORIGINS` | `https://example.vercel.app` for now (fixed in Part 7) |
   | `PUBLIC_APP_URL` | same as above for now |
   | `GEMINI_API_KEY` | from Part 4 |
   | `PLATFORM_ADMIN_EMAIL` | your team login email |
   | `PLATFORM_ADMIN_PASSWORD` | your team login password (12+ characters) |
   | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | leave empty for now (Part 9) |

   `SECRET_KEY` is generated by Render automatically. If the model name from Part 4 was different,
   change `GEMINI_MODEL` after the service is created (**Environment** tab).
3. Click **Apply** (or **Deploy Blueprint**). The first build takes 3 to 6 minutes. Watch the **Logs** tab
   until you see `startup complete` and `created platform admin`.
4. Copy the service address from the top of the page, e.g. `https://veltrix-api-ab12.onrender.com`.
   Save it as `BACKEND_URL`.

✅ Check: open `BACKEND_URL/ready` in your browser. It must say `{"status":"ready"}`.

> Render's free plan has no Shell tab. That's why your team account is created from the
> `PLATFORM_ADMIN_*` variables, and why the demo gym is loaded from your laptop (Part 8).

---

## Part 6. Frontend on Vercel (10 min)

1. vercel.com → **Add New…** → **Project** → import the `veltrix` repo.
2. **Root Directory**: click **Edit** → choose `frontend`. Framework shows **Vite**.
3. Open **Environment Variables** → add `VITE_API_URL` = your `BACKEND_URL` (no `/` at the end).
4. **Deploy**. Takes about a minute. Copy the address it gives, e.g. `https://veltrix-xyz.vercel.app`.
   Save it as `APP_URL`.

   Tip: **Settings** → **Domains** lets you change it to something nicer like `veltrix-app.vercel.app`
   for free. If you do, use the new address as `APP_URL` below.

---

## Part 7. Connect the two (5 min)

1. Render → your service → **Environment** → edit:
   - `FRONTEND_ORIGINS` = `APP_URL` (exactly, starting with `https://`, no `/` at the end)
   - `PUBLIC_APP_URL` = `APP_URL`
2. **Save Changes**. Render redeploys (2 to 3 minutes).

✅ Check: open `APP_URL`. You see the Veltrix sign-in screen. Click **Veltrix team** (top right), sign in
with your team login. You land on **Gyms** (empty for now).

Then, for safety: Render → **Environment** → delete `PLATFORM_ADMIN_PASSWORD` and
`PLATFORM_ADMIN_EMAIL` → **Save**. Your account stays; the password just stops sitting in settings.

---

## Part 8. Load the demo gym (10 min, on your laptop)

The demo gym (code `demo`) has a year of realistic members, payments, check-ins and coaching, so the
dashboard looks alive in the demo. It's a Pro gym.

```powershell
cd D:\Veltrix\veltrix\backend
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

$env:DATABASE_URL = "<your Supabase URI from Part 3>"
$env:DATA_SECRET  = "<the SAME DATA_SECRET you gave Render>"
python -m scripts.seed_demo --code demo --owner-email owner@demo.in --owner-password "<pick a demo password>"
```

It takes about a minute and prints the sign-in details. Save them.

> `DATA_SECRET` must be exactly the same as on Render, or the demo members' phone numbers won't match
> and they can't sign in.

Refresh it the day before every demo (so the dates are current):

```powershell
python -m scripts.seed_demo --code demo --reset --owner-email owner@demo.in --owner-password "<same password>"
```

`--reset` only ever deletes gyms marked as demos, never a real gym.

✅ Check: open `APP_URL/g/demo` → **Owner or trainer** → sign in → the dashboard shows charts.

---

## Part 9. Online payments: Razorpay test mode (15 min)

Test mode moves no real money, and needs no KYC.

1. dashboard.razorpay.com → make sure **Test Mode** is on (toggle at the top).
2. **Account & Settings** → **API Keys** → **Generate Test Key** (or use the one regenerated in Part 0).
   Save the **Key Id** (`rzp_test_...`) and **Key Secret**.
3. **Account & Settings** → **Webhooks** → **Add New Webhook**:
   - Webhook URL: `BACKEND_URL/payments/webhook`
   - Secret: generate one with the command from Part 1, step 5, and save it
   - Active events: tick **payment.captured** only
   - **Create Webhook**
4. Render → **Environment** → set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`
   → **Save**.

✅ Check (after the redeploy): sign in as the demo member (`APP_URL/g/demo`, phone `9812377788`, PIN
`2580`) → **Account** → **Pay** on a plan. In the Razorpay window choose **UPI** and enter
`success@razorpay`. Within a few seconds the membership date moves and a new invoice appears.
In Razorpay → **Webhooks** → your webhook, the delivery shows **200**.

When the advance comes: complete Razorpay KYC, switch to **Live Mode**, generate live keys, add the same
webhook in live mode, and swap the three values on Render. Nothing in the code changes.

---

## Part 10. Check the AI (5 min)

1. Sign in to the demo gym as a member: on a phone open `APP_URL/join/demo`, create an account and answer
   the questions. You get a plan within a few seconds.
2. Render → **Logs**. If you see `gemini plan rejected` or `rate limit`, the AI wasn't used and the rules
   engine made the plan instead (the member won't notice). The usual cause is a wrong `GEMINI_MODEL`
   name: fix it from Part 4 and save.

To test it from your laptop instead (same PowerShell window as Part 8):

```powershell
$env:GEMINI_API_KEY = "<your key>"
$env:GEMINI_MODEL   = "gemini-3.5-flash-lite"
python -m scripts.check_gemini
```

It prints `Engine used: gemini:...` when the AI works.

---

## Part 11. Keep the free servers awake (5 min)

Render's free plan sleeps after 15 idle minutes (the next visitor waits about 50 seconds). Supabase's
free plan pauses after a week without activity. A small GitHub job pings the backend every 10 minutes
from early morning to past midnight.

1. GitHub repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**:
   name `BACKEND_URL`, value your `BACKEND_URL`.
2. **Actions** tab → **Keep alive** → **Run workflow**.

✅ Check: the run goes green. GitHub sometimes delays scheduled runs, so still open the app 2 minutes
before any demo.

---

## Part 12. Onboard the client's gym (10 min)

1. `APP_URL/platform/login` → **Onboard a gym**:
   - Gym name, a short **gym code** (e.g. `irontemple`; it goes into their links),
   - Tier: **Pro trial**, 14 days (or Free),
   - Owner name, email and a temporary password.
2. Send the owner the sign-in details it shows.
3. With the owner (or on their behalf), do their first-day setup:
   - **Settings → Location**: stand in the middle of the gym floor → **Use my location** → **Save**.
   - **Settings → Gym and GST**: address, phone, GSTIN (leave empty if not registered).
   - **Settings → Plans and prices**: edit the starter plans to their real prices.
   - **Settings → Team**: add trainers.
   - **Settings → Join link**: share it on the gym's WhatsApp group, or print the QR code.

**Changing a gym's tier later:** platform console → click the gym → Tier **Free** or **Pro**, and an
optional **Pro until** date. When the date passes, the gym drops to Free on its own. Their data stays;
Pro screens just lock until they upgrade again.

---

## Part 13. Demo day

**Day before**
- [ ] Refresh the demo gym (Part 8, `--reset`).
- [ ] Demo gym → **Settings → Location** → set it to where the demo happens, so check-in works live.

**On the day**
- [ ] 2 minutes before: open `APP_URL` and sign in once (wakes the server).
- [ ] On your phone: open `APP_URL/g/demo` → browser menu → **Add to Home screen**. It opens like an app.

**Suggested flow (15 minutes)**
1. Sign-in screen, then the owner dashboard. Click a revenue bar, then a member in the list.
2. **Members → Renewal reminders** → the WhatsApp button.
3. **Record payment** (UPI) → open the GST invoice PDF.
4. On a phone: join from the link → questions → the AI plan with Indian meals → check in.
5. Trainer sign-in → **Today** → review a flagged plan → edit → send. Reply to a message.
6. Your platform console: show how you switch a gym between Free and Pro. This is how you'll sell it.

---

## When something breaks

| You see | Do this |
|---|---|
| "Can't reach Veltrix" | Server waking up; wait a minute. Still failing: Render → Logs. |
| Browser console shows **CORS** errors on every request | `FRONTEND_ORIGINS` on Render doesn't exactly match `APP_URL` (check `https`, no trailing `/`). |
| An error with **Reference: abc123…** | Render → Logs → search that code. Send me the lines around it. |
| Render build fails | Render → Events → the failed deploy → copy the last 30 lines and send them to me. |
| Members can't sign in after a change | `DATA_SECRET` was changed. Put the original value back. |
| Check-in says "you are X m from the gym" | Re-set the gym location standing inside; raise the radius to 80 to 100 m. |
| Payment done but membership not updated | Razorpay → Webhooks → deliveries. Not 200: check the URL and that the secret matches Render. |
| Supabase "project paused" | Supabase → Restore project. Check the keep-alive secret (Part 11). |

For any bug: tell me what you clicked, what you expected, and send a screenshot plus the Render log lines.
I'll fix it in the code and tell you exactly which files to replace and push.

---

## After the advance payment

| Upgrade | Why | Approx. cost |
|---|---|---|
| Render **Starter** | No sleeping, faster. Then delete `.github/workflows/keepalive.yml`. | $7 / month |
| Supabase **Pro** | Daily backups with 7-day restore, no pausing | $25 / month |
| Gemini **paid tier** | Higher limits; requests not used for Google's training | pay per use, small |
| Razorpay **live keys** | Real payments (Part 9, last paragraph) | 2% per transaction |
| Custom domain | e.g. `app.veltrix.in`; then update `FRONTEND_ORIGINS` and `PUBLIC_APP_URL` | domain fee |

After that, rotate the database password once: Supabase → **Project Settings** → **Database** → **Reset
database password**, then update `DATABASE_URL` on Render.
