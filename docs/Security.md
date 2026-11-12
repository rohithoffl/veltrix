# Security

What protects Veltrix, where it lives in the code, and what is still the operator's job. Written for the Veltrix team and for a security reviewer.

## 1. Who can do what

| Role | Sees | Cannot |
|---|---|---|
| Member | Own profile, plan, payments, invoices | Anything of another member or gym |
| Trainer | Members and clients of their gym, floor, plans | Any money (payments, revenue, invoices) |
| Owner (admin) | Everything in their own gym | Any other gym; the Veltrix console |
| Veltrix team (platform) | Console, all gyms | Nothing is hidden from them by design; every action is logged |

Every query is scoped by `tenant_id` taken from the signed token, never from the request body. Routes declare who may call them (`AdminUser`, `StaffUser`, `AnyUser`, `Platform`). `tests/test_v7_features.py` has a route-auth matrix that fails if a new route is added without an auth dependency (public routes are an explicit allowlist).

## 2. Sign-in and sessions

- Passwords and PINs are hashed with bcrypt. Passwords: 8 to 72 bytes, letters and numbers, common passwords refused. The Veltrix team account needs 12+ characters.
- Tokens are HS256 JWTs carrying kind, tenant and a `token_version`. The version is re-read from the database on every request, so suspending a gym, closing it, or changing a password signs out old tokens at once.
- Lifetimes: staff 12 h, members 30 days, Veltrix team 4 h, support sessions 30 min (all configurable by environment variable).
- Failed sign-ins are throttled per account (5 in 15 minutes) and per IP (30 in 15 minutes). The client IP is the last `X-Forwarded-For` hop, which is the one the host's proxy adds and a caller cannot forge.
- The Veltrix team can switch on two-step sign-in with an authenticator app (TOTP, RFC 6238). Codes cannot be reused. SMS codes were deliberately not built: they cost money per message, need India DLT registration, and can be taken over by SIM swap.
- There are no cookies, so CSRF does not apply. The token is held in `localStorage`; the Content-Security-Policy (below) is the main defence against script injection reading it.
- There are no emailed reset links. A member's PIN or a trainer's password is reset by the owner, and an owner's by the Veltrix team. This removes the whole class of reset-link attacks; it is a trade-off for convenience.

## 3. Support access (impersonation)

The Veltrix team can open a gym as its owner for 30 minutes. A reason is required, it is written to `impersonations`, the audit log and `security_events`, and the session cannot change the owner's sign-in details or sign the owner out. The app shows a banner while it is active.

## 4. Data protection

- **Row-level security** is on for every table in `public` (migration 0014 sweeps any table a later migration forgets). No policies exist, so Supabase's public REST API reads nothing; the backend connects as the table owner. A test fails if a table lacks RLS.
- Phone numbers are stored as a keyed hash (for lookup), an encrypted value, and the last four digits for display. The encryption key is `DATA_SECRET`.
- SQL is parameterised everywhere. The few f-string statements build only table or column names from fixed lists (reviewed, bandit B608).
- Uploads: gym logos and member photos are decoded and re-encoded with Pillow (PNG/JPEG/WebP only, no SVG or GIF, 1 MB limit, resized). Garbage and oversize files are refused.
- Invoices shared by WhatsApp use a signed, expiring (90 days), revocable link. The path is tamper-checked.
- Prices and payment amounts are decided on the server. A Razorpay payment is confirmed by signature (client) and webhook signature; an amount that does not match the order is recorded as `amount_mismatch`, not as paid.

## 5. Transport and browser

- HTTPS only; the API sends HSTS in production.
- API responses send `nosniff`, `X-Frame-Options: DENY`, a strict referrer policy, `Cache-Control: no-store`, and a `default-src 'none'` CSP.
- The web app (`frontend/vercel.json` on Vercel, `frontend/public/_headers` on Cloudflare Pages; keep them identical) sends a Content-Security-Policy with no inline scripts, HSTS, frame denial and a permissions policy. If you use your own API domain, add it to `connect-src`, `img-src` and `manifest-src`.
- CORS allows only the origins in `FRONTEND_ORIGINS`.
- API docs and the OpenAPI file are off when `APP_ENV=production`. Debug is never on.

## 6. Errors, logs, monitoring

- The user sees a plain message and a request id. Stack traces stay in the logs.
- Suspicious events (failed sign-ins, lockouts, failed 2FA, support access) go to `security_events`, kept 180 days, visible in the console.
- Request counts, errors and slow requests are counted per gym per day; uptime comes from the heartbeat job.

## 7. Dependencies and secrets

- Python and npm dependencies are pinned. At the last audit 50 known vulnerabilities were fixed by upgrading, and the git history was scanned for keys (none found). Re-run `pip-audit` and `npm audit` before every release.
- Secrets live only in Render and Vercel (or Cloudflare Pages) environment variables. `.env` files are git-ignored. Rotate any key that has ever been pasted into a chat, email or document.

## 8. Operator checklist

- [ ] `APP_ENV=production`, `SECRET_KEY` and `DATA_SECRET` 32+ random characters, different from each other.
- [ ] `FRONTEND_ORIGINS` is exactly the live web address.
- [ ] Remove `PLATFORM_ADMIN_EMAIL` and `PLATFORM_ADMIN_PASSWORD` after the first sign-in; switch on two-step sign-in.
- [ ] Turn on branch protection and secret scanning on GitHub.
- [ ] Take a database backup before each release (free Supabase has no point-in-time restore).
- [ ] Review `security_events` weekly.
- [ ] Get an independent penetration test before taking real payments at scale.

## 9. Reporting a vulnerability

Email the address in the Privacy Policy. Do not post details publicly. We will acknowledge within 3 working days.
