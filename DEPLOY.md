# Taking Veltrix live (free tiers, step by step)

Budget about 3 hours the first time, including WhatsApp. Do the parts in order; each one ends with a check so you know it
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

  GitHub Actions ── every 10 min: keeps Render awake ── daily 10:00 IST: WhatsApp renewal reminders
                                                                   │
                                                                   ▼
                                              Twilio WhatsApp Sandbox (now) or Meta Cloud API (later)
```

**Accounts you need** (all free; tick them off as you go)

| Site | Used for | Part |
|---|---|---|
| github.com | your code, CI tests, the scheduled jobs | 2, 11 |
| supabase.com | the database | 3 |
| aistudio.google.com | free Gemini key for AI plans | 4 |
| render.com | the backend API | 5 |
| vercel.com | the app people open | 6 |
| dashboard.razorpay.com | online payments, test mode | 9 |
| twilio.com (no Facebook needed) | WhatsApp messages for the demo | 10 |
| developers.facebook.com (needs a Facebook login) | WhatsApp via Meta directly, later | 10 (Option B) |

You do **not** need ngrok. Render gives the backend a public HTTPS address, which is all Razorpay's
webhook needs. ngrok is only for testing webhooks against your own laptop.

You don't need new accounts on these sites, only new **projects**. If you want Veltrix kept separate
from your personal and work accounts (useful if you ever sell the product or hire someone), create one
Google account such as `veltrix.app@gmail.com` first and use "Sign in with Google" everywhere below.

**Already deployed an earlier version?** Skip to [Updating to a new version](#updating-to-a-new-version)
at the end. You don't redo any part.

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

5. Generate three secrets. Run this **three times** and save each result in a password manager (Bitwarden,
   Google Password Manager, etc.), labelled `DATA_SECRET`, `JOBS_SECRET` and `RAZORPAY_WEBHOOK_SECRET`:

   ```powershell
   py -3.12 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   > `DATA_SECRET` encrypts members' phone numbers. **If you lose or change it, no member can sign in.**
   > Keep it safe, and never paste it into chats.

6. Also decide your Veltrix team login: an email and a password of 12+ characters. Save it too.

✅ Check: both commands print versions, and you have 4 things saved (DATA_SECRET, JOBS_SECRET,
RAZORPAY_WEBHOOK_SECRET, team login). `SECRET_KEY` is made by Render for you.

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
   | `JOBS_SECRET` | from Part 1 |
   | `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TOKEN` | leave empty (Meta, Part 10 Option B) |
   | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_SANDBOX_JOIN` | leave empty for now (Part 10 Option A) |
   | `PLATFORM_ADMIN_EMAIL` | your team login email |
   | `PLATFORM_ADMIN_PASSWORD` | your team login password (12+ characters) |
   | `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | leave empty for now (Part 9) |
   | `PUBLIC_API_URL` | this service's own address (known after the first deploy; add it then). Used in the invoice links sent on WhatsApp |
   | `PLATFORM_TOKEN_HOURS`, `USAGE_FLUSH_SECONDS`, `SLOW_REQUEST_MS` | already filled in render.yaml (4, 60, 1500); leave them |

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

Using Cloudflare instead? Skip to Part 6B.

1. vercel.com → **Add New…** → **Project** → import the `veltrix` repo.
2. **Root Directory**: click **Edit** → choose `frontend`. Framework shows **Vite**.
3. Open **Environment Variables** → add `VITE_API_URL` = your `BACKEND_URL` (no `/` at the end).
4. **Deploy**. Takes about a minute. Copy the address it gives, e.g. `https://veltrix-xyz.vercel.app`.
   Save it as `APP_URL`.

   Tip: **Settings** → **Domains** lets you change it to something nicer like `veltrix-app.vercel.app`
   for free. If you do, use the new address as `APP_URL` below.

---

## Part 6B. Frontend on Cloudflare instead of Vercel (15 min)

Vercel's free plan is for non-commercial use. Once a paying gym uses the app, host the frontend on Cloudflare
(free, commercial use allowed). Nothing in the app changes. Cloudflare's "Create application" flow deploys the site as a
Worker that serves the built files. Two files in `frontend` do what `frontend/vercel.json` does:

- `frontend/wrangler.jsonc` tells Cloudflare to serve the `dist` folder and to open any page directly (`not_found_handling: single-page-application`).
- `frontend/public/_headers` carries the security headers and caching rules.

Keep `_headers` and `vercel.json` in step: if you change one, change the other. There is no `_redirects` file; the
`wrangler.jsonc` setting replaces it.

1. Create a free account at cloudflare.com. Go to **Workers & Pages** → **Create application** → **Connect to Git** and choose the `veltrix` repo.
2. Fill in the form:
   | Setting | Value |
   |---|---|
   | Project name | `veltrix` (this becomes `veltrix.<your-account>.workers.dev`) |
   | Path | `frontend` |
   | Build command | `npm ci && npm run build` |
   | Deploy command | `npx wrangler deploy` |
   | Preview builds (non-production branches) | Off |
   | Cloudflare Access on the workers.dev address | Off (otherwise members are asked to sign in to Cloudflare) |
3. Variables: `VITE_API_URL` = your `BACKEND_URL` (no `/` at the end). If the build complains about Node, add `NODE_VERSION` = `20`.
4. **Deploy**. Copy the address, for example `https://veltrix.your-account.workers.dev`. This is your new `APP_URL`.
5. In Render, Environment, set `FRONTEND_ORIGINS` to the old and new addresses separated by a comma while you test.
   Save; Render restarts the backend.
6. Test on the new address: sign in as owner and as a member, refresh on an inner page such as `/members`, add the app to a
   phone home screen and reopen it, and look for "Content Security Policy" errors in the browser console.
7. Switch over: in Render set `PUBLIC_APP_URL` and `FRONTEND_ORIGINS` to the new address only. Links the app generates
   (the member join link, the enquiry link, invoice links) use `PUBLIC_APP_URL`, so QR codes printed before the switch keep
   pointing at the old address. Reprint them after switching, or keep the old address working until then.
   Delete the Vercel project once nothing points to the old address.

A custom domain (for example `app.yourgym.in`) is **Settings** → **Domains & Routes** inside the Worker. If you add your own
API domain, add it to `connect-src`, `img-src` and `manifest-src` in `_headers` (and in `vercel.json` if you still use Vercel).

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
python -m scripts.seed_demo --code demo --owner-email owner@demo.in --owner-password "<pick a demo password>" --member-phone "<YOUR mobile number>"
```

It takes about a minute and prints the sign-in details. Save them. The demo member (Priya Iyer) gets
**your** number and PIN `2580`, so you can sign in as her on your phone and receive her WhatsApp messages.
The other 140 demo members have made-up numbers and never get WhatsApp messages.

> `DATA_SECRET` must be exactly the same as on Render, or the demo members' phone numbers won't match
> and they can't sign in.

Refresh it the day before every demo (so the dates are current):

```powershell
python -m scripts.seed_demo --code demo --reset --owner-email owner@demo.in --owner-password "<same password>" --member-phone "<YOUR mobile number>"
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

✅ Check (after the redeploy): sign in as the demo member (`APP_URL/g/demo`, your mobile number, PIN
`2580`) → **Account** → **Pay** on a plan. In the Razorpay window choose **UPI** and enter
`success@razorpay`. Within a few seconds the membership date moves and a new invoice appears.
In Razorpay → **Webhooks** → your webhook, the delivery shows **200**.

When the advance comes: complete Razorpay KYC, switch to **Live Mode**, generate live keys, add the same
webhook in live mode, and swap the three values on Render. Nothing in the code changes.

---

## Part 9b. Check the AI (5 min)

1. Sign in to the demo gym as a member: on a phone open `APP_URL/join/demo`, create an account and answer
   the questions. You get a plan within a few seconds.
2. Render → **Logs**. If you see `gemini plan rejected` or `rate limit`, the AI wasn't used and the rules
   engine made the plan instead (the member won't notice). The usual cause is a wrong `GEMINI_MODEL`
   name: fix it from Part 4 and save.

To test it from your laptop instead (same PowerShell window as Part 8):

```powershell
$env:GEMINI_API_KEY = "<your key>"
$env:GEMINI_MODEL   = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"
python -m scripts.check_gemini
```

It prints `Engine used: gemini:...` when the AI works.

---

## Part 10. WhatsApp messages (20 min)

What members get (Pro gyms only, and only members who ticked "Send me … on WhatsApp"):
- a **welcome** message when they join from the link or are added at the desk,
- a **renewal reminder** a set number of days (default 7) before their membership ends, sent once, every
  morning at 10:00 IST.

There are two ways to connect WhatsApp. **Use Option B (Meta) now that your Facebook login works.** It's
free, messages come from a proper WhatsApp business number, and the same setup becomes the real one after
the advance. Option A (Twilio) is the fallback if Meta is ever stuck.

| | Option A: Twilio Sandbox | Option B: Meta directly |
|---|---|---|
| Facebook login needed | **No** (email and phone only) | Yes |
| Cost | Free trial credit (currently $15, enough for thousands of test messages) | **Free**: Meta's test number doesn't charge |
| Who can receive | Any phone that first sends a "join" code to Twilio's number (renew every 3 days) | Up to 5 numbers you verify once |
| Good for | Fallback | **The demo, now**, and going live later |
| Going live for real members | Still needs a Facebook login on Meta's side (see "After the advance payment") | Same |

You don't need ngrok for either.

### Option A: Twilio Sandbox (no Facebook)

**A1. Create a Twilio account (5 min)**

1. twilio.com → **Start for free** (or go to `twilio.com/try-twilio`). Sign up with the Veltrix email
   (or your own), verify the email, then verify your mobile number by SMS.
2. If it asks what you're building, pick **WhatsApp** / **Alerts & notifications** and **Python**. The
   answers don't change anything.
3. On the Console home page, find **Account Info**. Copy the **Account SID** (starts with `AC`) and the
   **Auth Token** (click **Show**). Save both in your password manager as `TWILIO_ACCOUNT_SID` and
   `TWILIO_AUTH_TOKEN`.

> The Auth Token is like a password for your Twilio account. Don't paste it into chats or screenshots.

**A2. Switch on the WhatsApp Sandbox (5 min)**

1. Twilio Console → left menu **Messaging** → **Try it out** → **Send a WhatsApp message**. (If you
   don't see it, search the Console for "WhatsApp sandbox".)
2. The page shows the Sandbox number **+1 415 523 8886** and a code like **`join bright-tiger`**.
   Save that exact text as `TWILIO_SANDBOX_JOIN`.
3. On **your phone**, open WhatsApp and send that exact text to **+1 415 523 8886** (or scan the QR code
   on the page). Twilio replies that you've joined. ✅

Every phone that should get messages has to do step 3 once. The join lasts **3 days**, after which the
phone sends the code again. Plain-text messages also need the phone to have messaged the Sandbox within
the last 24 hours, and sending the join code counts. So on demo day, send the code from each demo phone
that morning.

**A3. Connect it to Veltrix (5 min)**

1. Render → **Environment** → set:
   - `TWILIO_ACCOUNT_SID` = from A1
   - `TWILIO_AUTH_TOKEN` = from A1
   - `TWILIO_SANDBOX_JOIN` = the join text from A2 (shown to gym owners as instructions)
   - leave `TWILIO_WHATSAPP_FROM` as `whatsapp:+14155238886`
   - leave `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_TOKEN` **empty** (when those are set, Veltrix uses Meta instead)
2. **Save Changes** and wait for the redeploy.
3. Sign in to the demo gym as the owner → **Settings → WhatsApp**. It shows **Connected** and a yellow
   **Test mode (Twilio Sandbox)** note. Enter your mobile number under **Send a test message** →
   **Send test**.

✅ Check: the welcome message arrives on your WhatsApp from +1 415 523 8886. If it fails, **Recent
messages** says why. The usual reason is that the phone hasn't sent the join code in the last 3 days.

Messages come from Twilio's number and show a Twilio name rather than "Veltrix", which is normal for the
Sandbox. Each message uses a little of the trial credit.

The daily reminders are switched on in Part 11.

---

### Option B: Meta directly (free, recommended)

About 30 minutes, plus waiting for template approval. If both Meta and Twilio are set up, Meta is used and
Twilio is ignored, so you can leave the `TWILIO_*` values empty.

**What's free and what isn't**

| | Free version (now) | Paid version (after the advance) |
|---|---|---|
| Sender | Meta's test number (`+1 555…`), shown as "Test Number" | Your own number with the name **Veltrix** or the gym's name |
| Who receives | Only the **5 numbers** you add to the test list | Any member who opted in |
| Cost | ₹0 | About ₹0.115 + GST per welcome or reminder (Meta's India utility rate) |
| Needs | A Facebook login | A spare SIM, a payment method, and business verification for more than 250 people a day |

So for now: put your own number, the client's number and up to 3 demo phones on the test list. Messages
to anyone else (the demo gym's made-up members) are refused by Meta and show as **Failed: not on the
allowed list** under Recent messages. That's expected and costs nothing.

Before you start, make sure you can log in at **developers.facebook.com** and **business.facebook.com**
with your recovered Facebook account, and that two-factor login is on (Facebook → Settings → Accounts
Centre → Password and security). Meta often blocks new developer accounts on a freshly recovered profile
for a day or two; if it says your account can't create apps yet, wait and retry.

#### B1. Create the Meta app and get the test number

1. developers.facebook.com → log in with Facebook → **My Apps** → **Create App**.
   - App name: `Veltrix`. Contact email: yours.
   - Use case: **Connect with customers through WhatsApp** (wording can vary; pick the WhatsApp one).
   - Business portfolio: **Create a business portfolio** named `Veltrix` if you don't have one.
   - **Create app**.
2. In the app, open **WhatsApp** → **API Setup**.
   - **From**: Meta shows a test number (starts `+1 555…`). Under it, copy the **Phone number ID** (a
     long number). Save it as `WHATSAPP_PHONE_NUMBER_ID`. (Not the phone number itself.)
   - **To**: click **Manage phone number list** → add your own mobile number → enter the code WhatsApp
     sends you. Add the client's number too if they'll watch the demo on their phone.
   - Click **Send message**. A "Hello World" message should arrive on your WhatsApp. ✅ Meta works.

#### B2. A permanent access token

The token on the API Setup page expires in a day. Make one that doesn't:

1. business.facebook.com → **Settings** (gear) → **Users** → **System users** → **Add**.
   Name `veltrix-server`, role **Admin** → **Create system user**.
2. With it selected: **Assign assets** → **Apps** → `Veltrix` → **Full control** → **Assign**.
   Then **Assign assets** → **WhatsApp accounts** → the test account → **Full control** → **Assign**.
3. **Generate new token** → app `Veltrix` → expiry **Never** → tick `whatsapp_business_messaging` and
   `whatsapp_business_management` → **Generate**. Copy it **now** (it's shown once). Save it as
   `WHATSAPP_TOKEN`.

#### B3. Create the two message templates

WhatsApp only lets a business start a conversation with a pre-approved template.

business.facebook.com → **WhatsApp Manager** → **Message templates** → **Create template**. Make sure the
account at the top is the **test** WhatsApp account from B1.

**Template 1**
- Category: **Utility**. Name: `veltrix_welcome`. Language: **English**.
- Body (copy exactly, including the numbered variables):

  ```
  Hi {{1}}, your membership account at {{2}} is ready. Your member ID is {{3}}. Sign in any time to check in, see your plan and track your streak: {{4}}
  ```
- Samples for the variables: `Priya`, `Iron Temple Fitness`, `C042`, `https://veltrix-app.vercel.app/g/demo`
- **Submit**.

**Template 2**
- Category: **Utility**. Name: `veltrix_renewal`. Language: **English**.
- Body:

  ```
  Hi {{1}}, your {{2}} membership ends on {{3}}. Renew at the front desk or in the app to keep training without a break.
  ```
- Samples: `Priya`, `Iron Temple Fitness`, `12 Nov 2026`
- **Submit**.

Approval usually takes minutes, sometimes up to a day. Don't add offers or discounts to these texts:
promotional wording turns them into "Marketing" templates, which cost more and can be rejected.
If you picked **English (US)** instead of **English**, set `WA_TEMPLATE_LANG` to `en_US` on Render.

#### B4. Connect it to Veltrix

1. Render → **Environment** → set `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_TOKEN` → **Save**.
2. After the redeploy: sign in to the demo gym as the owner → **Settings → WhatsApp**. It shows
   **Connected**. Enter your mobile number under **Send a test message** → **Send test**.

✅ Check: the welcome message arrives on your WhatsApp. If it fails, the error under **Recent messages**
says what to fix (most often: number not on the test list, or template not approved yet).

**B5. Test it the way a member gets it**

1. Make sure a demo phone's number is on the test list (B1 step 2).
2. Open the demo gym's join link on that phone, join with that number and **tick** "Send me updates on
   WhatsApp". The welcome message arrives within seconds.
3. For the renewal reminder: as the owner, record a payment for that member on a package that ends
   within the next 7 days (or raise **Settings → WhatsApp → Days before the end date**), then run the **Daily jobs** workflow by hand: GitHub →
   **Actions** → **Daily jobs** → **Run workflow** (Part 11). The reminder arrives.

**When the advance comes:** follow "WhatsApp with a real number" at the end. You keep the same app,
token and templates; you add a real number and a payment method, and change one value on Render.

---

## Part 11. Scheduled jobs: keep the servers awake, send reminders (5 min)

Two small GitHub jobs are already in the code:
- **Keep alive** calls `/jobs/heartbeat` every 10 minutes. It also records an uptime check, which the Veltrix
  console uses to show each client's downtime, so it must keep running (it needs both secrets below). It pings the backend every 10 minutes from early morning to past midnight, because Render's
  free plan sleeps after 15 idle minutes (the next visitor waits about 50 seconds) and Supabase's free
  plan pauses after a week without activity.
- **Daily jobs** runs at 10:00 IST and sends the WhatsApp renewal reminders.

1. GitHub repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**, twice:
   - `BACKEND_URL` = your `BACKEND_URL`
   - `JOBS_SECRET` = the same `JOBS_SECRET` you gave Render
2. **Actions** tab → **Keep alive** → **Run workflow**. Then **Daily jobs** → **Run workflow**.

✅ Check: both runs go green. Open the **Daily jobs** run → **Send renewal reminders** step: it prints
something like `{"gyms":1,"sent":0,...}`.

To see a reminder on your phone: as the owner, record a **Monthly** payment for the demo member Priya
(your number, from Part 8) with **Starts on** set so it ends within 7 days, then run **Daily jobs**
again. With Twilio, your phone must have sent the join code in the last 24 hours.

GitHub sometimes delays scheduled runs by a few minutes, so still open the app 2 minutes before any demo.

---

## Backups

Supabase's free plan has no point-in-time restore, so the repo includes a **Database backup** job
(`.github/workflows/backup.yml`). Every night at 02:00 IST it dumps the whole database, encrypts it, and keeps it
for 30 days as a private artifact on the workflow run.

1. Supabase, Project Settings, Database: copy the **Session pooler** connection string (port 5432), with your
   database password filled in.
2. GitHub, Settings, Secrets and variables, Actions, add two repository secrets:
   - `BACKUP_DATABASE_URL` = that string
   - `BACKUP_PASSPHRASE` = a long random phrase. Save a copy in a password manager. Without it a backup cannot be opened.
3. Actions, **Database backup**, **Run workflow**. When it goes green, open the run and download
   `veltrix-db-backup`.

Open a backup (on a computer with Postgres tools and gpg):

```
gpg --output veltrix.dump --decrypt veltrix-2026-11-10.dump.gpg
pg_restore --no-owner --dbname "<a new empty database URL>" veltrix.dump
```

Practise this restore once into a throwaway database before you need it for real. A backup you have never restored
is not yet a backup. Keep a copy off GitHub too (download one a month to a drive you control). Supabase **Pro**
adds daily backups with a 7-day restore on top.

Why not a Google Sheet: a sheet holds about 10 million cells in total, cannot keep the tables linked together,
cannot be restored into the app, and would put every member's name, phone number and health answers in a Google
account, which the privacy documents do not cover.

---

## Part 12. Onboard the client's gym (20 min)

1. `APP_URL/platform/login` → **Onboard a gym**:
   - Gym name, a short **gym code** (e.g. `irontemple`; it goes into their links),
   - Tier: **Pro trial**, 14 days (or Free),
   - **Colour scheme**: pick one of the 8 presets, or **Custom** and enter the gym's two brand colours
     (main and highlight, e.g. from their logo or signboard). The preview below the swatches shows how
     buttons and tiles will look. Their staff app, member app, sign-in page (`/g/<code>`) and join link
     all use it. Only you can change it later (platform console → click the gym); gym staff and
     members can't.
   - Owner name, email and a temporary password.
2. Send the owner the sign-in details it shows.
3. With the owner (or on their behalf), do their first-day setup:
   - **Settings → Location**: stand in the middle of the gym floor → **Use my location** → **Save**.
   - **Settings → Gym and GST**: address, phone, GSTIN (leave empty if not registered).
   - **Settings → Packages**: edit the starter packages to their real ones. For "12 months + 2 months
     free": Length 12 **Months**, Free months 2. For "9 months + 1 free": Length 9, Free months 1. Add
     benefits members should see (guest passes, locker, diet consultation).
   - **Settings → Offers**: add any running promotion, e.g. "Diwali offer", Gives **Extra months free** 1,
     Ends on the last day. Leave packages unticked to apply it to every membership. Offers end on their own.
   - **Settings → WhatsApp**: welcome and reminders are on by default for Pro gyms; set how many days
     before the end date to remind.
   - **Settings → Team**: add trainers. A trainer sees the dashboard (without revenue), every member,
     renewal reminders, check-ins and streaks, and can coach any member. They onboard new clients
     (below) and can take that first membership payment. They can't see payment amounts or invoices,
     record other payments, reset PINs, deactivate members or change settings.
   - **Settings → Gym and GST → Streaks**: rest days allowed in any 7 days (default 2). Members pick any
     days, together or apart. Every 14 counted days earn a streak freeze (2 at most) that covers one extra
     missed day automatically.
   - **Settings → Rewards**: every gym starts with "90-day streak: any one store item free". Add more,
     like "30-day streak: a free shake" or "100 visits: a T-shirt". Members see their progress; when one is
     earned, the dashboard shows "rewards to hand out" and staff press **Give reward** on the member's page
     (a store item comes off the stock).
   - **Settings → Join link**: share it on the gym's WhatsApp group, or print the QR code.

**Levels, records, challenges, the gym TV and the scorecard**

- **Levels:** members earn XP for each visit (10), counted workout (15), weekly check-in (20), new personal
  record (25), badge (30), renewal (50) and finished challenge (100). The levels are Rookie, Regular (300), Grinder (1,000),
  Beast (2,500) and Legend (5,000). The level shows as a coloured ring in staff lists and on the member's Home.
- **Share cards:** members tap **Share** on a badge, level, streak or new record to get an image in the gym's
  colours for WhatsApp status or Instagram. That's free advertising for the gym.
- **Personal records:** members log lifts, reps and run times (Home → Personal records); trainers can log them from
  the member's page. A new best gets confetti and 25 XP.
- **Monthly challenge:** **Settings → Challenges → New challenge** (it suggests "16 workouts in <month>"). Add a
  reward if you like. Members see their progress, and finishing earns 100 XP.
- **Leaderboard:** members see this month (or the last 30 days) by workouts, visits or XP, by first name only. They
  can hide themselves under **Account → Leaderboard**. Staff see it under **Floor → Leaderboard**.
- **Gym TV:** on a smart TV or a laptop connected to one, sign in as the owner or a trainer, then **Floor → Open TV
  screen**. It shows the leaderboard, the challenge, the longest streaks and a ticker of new badges and records. It
  refreshes every minute and uses first names only. Hidden members never appear.
- **Scorecard** (side menu): per coach, per week: average reply time to messages, check-ins answered, plans sent,
  PT sessions, clients onboarded, and how many of their clients trained and kept a streak. Trainers see their own;
  the owner sees everyone.

**Onboarding a client at the desk (owner or trainer)**

1. **Members → Onboard a client** (or the button on the trainer's dashboard).
2. Tap the circle to **take their photo** (the browser asks for camera permission the first time; allow it).
3. Name and mobile, then **Fitness details**: sex, age, height, weight, body fat, chest, waist, hips, arm,
   thigh, goal, experience, training days, food (veg, egg, non-veg, Jain, vegan), health conditions, pain
   or old injuries, and notes for coaches. Their plan is made straight away, so they skip the questions.
4. **Membership**: pick the start date and the package; the end date fills in by itself. Pick how they paid.
5. **Save client**. A welcome card opens with their membership, a motivational line, the app link, gym
   code and PIN, and a QR code. Press **Send on WhatsApp** (it opens WhatsApp with the message ready, you
   press send) or let them scan the QR now.
6. When they open the link on their phone, the app offers **Add to home screen** (a one-tap button on
   Android; Share → Add to Home Screen steps on iPhone). The icon opens straight on your gym's sign-in with
   their number filled in. They type the PIN and they're in, with their plan ready.

Re-measure from the member's page (**Body measurements → Add measurement**); it shows the change since
the first visit.

**How colours and light/dark mode work**

| What | Who decides | Where |
|---|---|---|
| Colour scheme of a gym | **Only you** (platform console → click the gym → Colour scheme) | Saved on the gym; everyone at that gym sees it after a refresh |
| Dark or light mode | Each person, on their own device | Sun/moon button: sidebar bottom on a laptop, top bar on a phone, top right on sign-in pages |

The Veltrix sign-in page (`APP_URL/login`) and your platform console always use the Veltrix colours.
New people start in dark mode; the choice is remembered on that device.

**Changing a gym's tier later:** platform console → click the gym → Tier **Free** or **Pro**, and an
optional **Pro until** date. When the date passes, the gym drops to Free on its own. Their data stays;
Pro screens just lock until they upgrade again.

---

## Part 13. Demo day

**Day before**
- [ ] Refresh the demo gym (Part 8, `--reset`).
- [ ] Demo gym → **Settings → Location** → set it to where the demo happens, so check-in works live.
- [ ] Note the client gym's brand colours (logo, signboard or Instagram) so you can set them as a
      Custom scheme during the demo.

**On the day**
- [ ] 2 minutes before: open `APP_URL` and sign in once (wakes the server).
- [ ] On your phone: open `APP_URL/g/demo` → browser menu → **Add to Home screen**. It opens like an app.

**Suggested flow (15 minutes)**
1. Sign-in screen, then the owner dashboard. Click a revenue bar, then a member in the list.
   Tap the sun/moon button to show light mode, then back.
   In a second browser tab, open your platform console → click the demo gym → pick the scheme closest
   to the client's brand (or **Custom** with their colours) → **Save**. Refresh the owner tab: the whole
   app is in their colours. Open `APP_URL/g/demo` on your phone: the member sign-in matches.
   Explain that each gym gets its own colours, set by Veltrix during onboarding.
2. **Settings → Packages** ("12 months + 2 free", "9 months + 1 free") and **Offers** (Diwali).
   **Record payment → Store purchase**: tick "Not a member", add two shakes, **Record sale**. Show it in
   Billing and the stock going down in Store.
3. **Record payment** for Priya → pick "9 months + 1 free" → tap the Diwali offer → show the end date
   update → save → open the GST invoice PDF.
4. **Settings → WhatsApp** → **Send test** to your own phone and show the message arriving.
   (Morning of the demo: send the Twilio join code from your phone and the client's phone.)
5. On a second phone that has sent the join code (not Priya's number): join from the link (tick WhatsApp updates) → the welcome
   message arrives → questions → the AI plan with Indian meals → check in.
6. Trainer sign-in: their dashboard (no revenue), **Onboard a client** with the client's photo and
   measurements → the welcome card → **Send on WhatsApp** to the client's phone → on that phone, open the
   link, **Add to home screen**, sign in. Then **Floor → Streaks** (who must train today), a member's
   **Give reward**, and **Coaching** → review a flagged plan → edit → send.
   On the member's phone: **Home → Level, badges and rewards**, log a deadlift under **Personal records** (confetti),
   **Share** the card, then **Leaderboard**. Finish on the owner's **Scorecard** and the **TV screen** (Floor → Open
   TV screen) on the meeting-room TV.
7. Your platform console: switch the demo gym to **Free** and show the locked Pro screens, then back to
   **Pro**. This is how you'll sell it.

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
| WhatsApp test says the phone "hasn't joined the Twilio Sandbox" | From that phone, send the join text to +1 415 523 8886 on WhatsApp (Part 10, A2). It expires after 3 days. |
| Twilio says "Account SID or Auth Token is wrong" | Copy both again from Twilio Console → Account Info into Render. |
| WhatsApp test says the number isn't on the allowed list | (Meta) Meta → API Setup → **To** → Manage phone number list → add and verify it. |
| WhatsApp says the template doesn't exist | Template still in review, or the name/language differs. Names must be exactly `veltrix_welcome` / `veltrix_renewal`. |
| WhatsApp says the token expired | You used the temporary token. Make the permanent System User token (Part 10b). |
| No renewal reminders | Gym is Free, reminders off in Settings → WhatsApp, member didn't opt in, or the **Daily jobs** run failed (check `JOBS_SECRET` matches on GitHub and Render). |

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
| WhatsApp **real number** | Message every member, not just test phones (see below) | about ₹0.12 per utility message + GST (Twilio adds about $0.005) |
| Custom domain | e.g. `app.veltrix.in`; then update `FRONTEND_ORIGINS` and `PUBLIC_APP_URL` | domain fee |

After that, rotate the database password once: Supabase → **Project Settings** → **Database** → **Reset
database password**, then update `DATABASE_URL` on Render.

### WhatsApp with a real number (after the advance)

Every route to messaging real members goes through Meta, and Meta requires someone to log in with
Facebook once to own the WhatsApp Business account. Twilio's own sign-up for a real sender also asks you to
log in with Facebook. Ways to get that login:
- **Recover your account**: on facebook.com choose **Forgotten password?** or go to `facebook.com/hacked`
  if someone else took it over.
- If it's gone for good, create a new Facebook account in your real name (Meta allows one personal
  account per person).
- Or a trusted business partner logs in, creates the **Veltrix** business portfolio, and adds you as an
  admin. You then use **Business Settings** without needing to log in to Facebook much.
- A gym can also connect its **own** number with the owner's Facebook login (Settings → WhatsApp →
  "Use your gym's own WhatsApp number"), and messages then show the gym's name.

Avoid "WhatsApp API without Meta" services that link a personal number by QR code (whatsapp-web.js,
Baileys and similar). They break WhatsApp's terms, and the number can be banned without warning.

**Via Meta directly:**

1. Get a phone number that is **not** registered on WhatsApp (a new SIM, or remove WhatsApp from an old one).
2. Meta app → **WhatsApp → API Setup** → **Add phone number** → display name **Veltrix** (or the gym's name)
   → verify the number by SMS.
3. Business Settings → **Business info** → start **Business verification** (needs company documents,
   such as your company's registration). Without it, Meta limits how many people you can message a day.
4. WhatsApp Manager → **Payment settings** → add a payment method. Meta charges per delivered message
   (utility messages in India are about ₹0.115 each, plus GST, at the time of writing).
5. Create the same two templates on the new account, give the system user access to it, and put the new
   **Phone number ID** in `WHATSAPP_PHONE_NUMBER_ID` on Render.

A gym that wants messages to come from its own number can do steps 1 to 5 itself and paste its Phone number
ID and token in **Settings → WhatsApp → Use your gym's own WhatsApp number**.

**Or via Twilio (keeps your current setup):** Twilio Console → **Messaging** → **Senders** → **WhatsApp
senders** → register your number (this is the step with the Facebook login). Create the two messages as
**Content templates** in Twilio (Content Template Builder, same wording as Option B3, category Utility) and
submit them for WhatsApp approval. Then on Render set `TWILIO_WHATSAPP_FROM` to your number,
`TWILIO_CONTENT_SID_WELCOME` and `TWILIO_CONTENT_SID_RENEWAL` to the two template SIDs (they start `HX`), and
clear `TWILIO_SANDBOX_JOIN`. Upgrade the Twilio account from trial (add a card).

---

## Updating to a new version

When I send you a new zip (like this one with the new look and gym colours):

1. Unzip it over your local `veltrix` folder (replace files when asked). Your `.env` files are not in the
   zip, so they stay as they are.
2. Push it:
   ```
   cd veltrix
   git add -A
   git commit -m "Update to the new version"
   git push
   ```
3. Render and Vercel redeploy on their own (3 to 5 minutes). Database changes apply themselves when the
   backend starts: Render → Logs shows `migrations applied now: ['0005_gym_theme']` (only the first time).
4. Check: open `APP_URL`, hard-refresh (Ctrl+Shift+R), and you see the new look with the sun/moon button.

Existing gyms get the Veltrix colours until someone picks a scheme. Nothing else changes for them.

---

## Updating to the version with the Veltrix console, GST per package and invoices

This release adds database migrations `0009` to `0017` (activities and PT, gym logos, trial and subscription lifecycle,
monitoring, simple screens, a row-level-security sweep, extra indexes, shop requests and the UPI scanner, Veltrix invoices). They apply themselves when the backend starts.
Check Render, Logs for `migrations applied now: [...]`.

Before you deploy:
1. In Render, Environment: add `PUBLIC_API_URL` (your backend address). Keep `FRONTEND_ORIGINS` exactly equal to the Vercel address.
2. In GitHub, Settings, Secrets, Actions: confirm `BACKEND_URL` and `JOBS_SECRET` exist. Run **Keep alive** once by hand and check it goes green.
3. The web app now sends a strict Content-Security-Policy (`frontend/vercel.json`). It allows the backend only on `*.onrender.com`.
   If you put the backend on your own domain, add that domain to `connect-src`, `img-src` and `manifest-src` in `vercel.json` and `frontend/public/_headers` (used on Cloudflare Pages, see Part 6B).
4. Several Python packages were upgraded to fix known vulnerabilities (see `backend/requirements.txt`). Render rebuilds them on deploy.
5. Take a database export first (Supabase, Database, Backups, or `pg_dump`).

After you deploy:
1. Sign in at `/platform/login`, open **Security** and switch on two-step sign-in with an authenticator app.
2. Delete `PLATFORM_ADMIN_EMAIL` and the matching password variable from Render.
3. **Rotate every key that has ever been pasted into a chat or document** (Supabase database, Razorpay, Gemini, WhatsApp, `SECRET_KEY`, `DATA_SECRET`).
   Changing `DATA_SECRET` makes stored phone numbers unreadable, so only change it before you have real members.
4. Put the Render service and the Supabase project in the same region. Today the app is in Singapore and the database in eu-west-1, which adds
   about 150 ms to every query.
5. Ask a Chartered Accountant to confirm the GST rate for gym services and each activity, then set it per package in Settings, Packages.
6. Have a lawyer review `docs/legal`, fill the placeholders and publish the Privacy Policy and Terms.
