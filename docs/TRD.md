# Technical Requirements Document

## Stack

| Layer | Choice |
|---|---|
| Frontend | React 18.3, Vite 5, react-router 6, recharts 3, installable PWA |
| Backend | Python, FastAPI, SQLAlchemy (text SQL), psycopg 3, Pillow, bcrypt 5, reportlab-style PDF service |
| Database | PostgreSQL 16, Supabase transaction pooler |
| Hosting | Vercel or Cloudflare Pages (web), Render free web service (API), GitHub Actions (heartbeat) |
| Payments | Razorpay (test mode until the advance payment) |
| Messaging | `wa.me` links; WhatsApp Business API on hold |
| AI | Google Gemini for plan wording (optional, rules engine works without it) |

## Functional requirements

See `PRD.md` for the list. Technical notes per requirement:

- **Per-gym features**: `tenants.modules` (jsonb) overrides the tier; resolved in `tiers.resolve`.
- **Activities and PT**: `membership_plans.kind` plus `activity` label; add-ons need an active membership (409).
- **GST**: `membership_plans.gst_rate` (null = gym default); frozen in `invoices`; gym with no GSTIN charges 0%.
- **Invoices**: sequential per gym and financial year; PDF with gym logo; share link is a signed JWT (90 days, revocable by `share_token_version`).
- **30-day plans**: `run_plan_refresh` job, `plan_refresh_days = 30`.
- **Simple UI**: `users.ui_mode` (auto, simple, full) plus age from the profile; `simple_ui` returned by `/auth/me`.
- **Console**: `/platform/*` endpoints, 2FA optional (TOTP).

## Non-functional requirements

| Area | Target | How |
|---|---|---|
| Availability | Best effort on free tier; cold start up to ~1 minute | Heartbeat every 10 min; "can't reach Veltrix" screen with retry |
| Latency | Median API response under 500 ms | Indexed queries, selected columns, gzip, pooled connections; slow requests counted per gym |
| Security | See `Security.md` | RLS, scoped queries, throttling, CSP |
| Privacy | DPDP Act primary, GDPR secondary | Consent at join, erasure endpoint, retention rules (see legal docs) |
| Accessibility | Usable by people over 40 | Simple mode, plain language, large targets |
| Observability | Know when a gym is unhappy | Per-gym usage, errors, uptime, security events, audit log |
| Compatibility | Low-end Android, slow 3G | Lazy routes, small bundles, skeletons, offline page, self-hosted fonts |

## Performance checklist: what is built, what is optional, what does not apply

| Item | State |
|---|---|
| Skeleton screens, lazy routes (code splitting), debounced search, no duplicate calls | Built |
| gzip, indexes, selected columns, pagination, N+1 removed on packages and offers | Built |
| WebP for logos, lazy-loaded images, self-hosted fonts | Built |
| Connection pooling, request timeouts on outbound calls | Built (Supabase pooler; Gemini and Razorpay timeouts set) |
| Real-user monitoring and slow-request counting | Built (own tables, no third party) |
| Streaming responses | Not needed (responses are small; PDFs are generated per request) |
| Virtualised long lists | Add if a list passes a few thousand rows; lists are paginated today |
| Redis cache, job queue, load balancer, CDN for the API, SSR | Infrastructure-level; optional later, not available on free tiers. Vercel already serves the web app from a CDN |
| OpenTelemetry | Optional; the built-in monitoring covers launch needs |
| Slow-device testing | Manual: test on a low-end Android over throttled 3G before each release |

## Testing

`backend/tests`: real Postgres, about two minutes. Covers auth matrix, RLS coverage, GST, lifecycle, branding, invoices, 2FA, erasure, monitoring. Frontend is checked by `npm run build` and manual passes on phone, tablet and desktop in light and dark.
