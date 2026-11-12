# Architecture

## Overview

```
Phone / tablet / laptop (PWA, React + Vite)         Vercel or Cloudflare Pages (static, CDN)
          |  HTTPS, Bearer token
          v
FastAPI backend (Python)                            Render (free web service)
   routers -> services -> SQL (psycopg3 via SQLAlchemy text)
          |                      |                 \
          v                      v                  v
PostgreSQL 16 (Supabase)     Razorpay (payments)   Google Gemini (plan wording, optional)
                             WhatsApp: wa.me links now; Meta or Twilio API later
GitHub Actions: pings /jobs/heartbeat every 10 minutes (keeps Render awake, measures uptime)
```

## Decisions (kept deliberately boring)

- **One backend, one database.** A single FastAPI service and one Postgres. No queue, cache or microservices at this size. They are added only when measurements call for them.
- **Multi-tenancy by `tenant_id`** on every row, enforced in every query, with RLS enabled as a second wall.
- **Plain SQL** through `text()` with bound parameters; schema by numbered migrations applied at start-up.
- **Tokens are stateless JWTs** with a `token_version` re-read per request so a gym can be suspended instantly.
- **Features are modules.** `tiers.py` defines the module catalog. A gym's tier decides the default, and the Veltrix team can override each module per gym. The check is on the server (`require_feature`: 402 for a tier gap, 403 for a switch-off); the app only hides the menu.
- **Lifecycle** of a gym: trial, subscribed, suspended, closed. The Veltrix team moves it; suspending bumps every user's `token_version`.
- **Plans** are produced by a rules engine (`plan_engine`), optionally worded by Gemini, refreshed every 30 days by a job. For members aged 40+ the text is simplified (`plain.py`).
- **Money** in paise, GST per package frozen on the payment and invoice.
- **Invoices** are PDFs rendered on demand. A signed, expiring link lets the member open theirs from WhatsApp without signing in.
- **Branding** is data (gym logo, name, theme); Veltrix marks are code and cannot be overridden.
- **Monitoring** is built in: per-gym daily request, error and slow counts (flushed every 60 s), uptime from heartbeat gaps, security events, an audit log. No third-party tracker.

## Backend layout

`routers/` HTTP and auth; `services/` business rules (billing, offers, streaks, coaching, whatsapp, razorpay, pdf, logo, invoice_share, totp, monitoring); `plan_engine/`; `tiers.py`, `security.py`, `observability.py`, `db.py`, `config.py`.

## Frontend layout

`pages/{auth,owner,coach,member,platform}`, `components/`, `lib/` (`api`, `auth`, `theme`, `format`, `useApi`), `styles/app.css`. Routes are lazy-loaded; the shell chooses navigation by role.

## Environments

Local (Postgres on your machine), production (Render + Supabase + Vercel). Configuration is by environment variables only; see DEPLOY.md.

## Scaling path (when needed, in this order)

1. Move the backend and database to the same region.
2. Paid Render instance (no sleep) and a paid Supabase plan with backups.
3. Add Redis for rate limits and caching and a worker for jobs (WhatsApp, PDFs) when volume justifies it.
4. Read replica for the Veltrix console and reports.
