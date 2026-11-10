# API Guide

JSON over HTTPS. Base URL is `VITE_API_URL`. When `APP_ENV` is not production, the full, always-current reference is at `/docs` (Swagger) on the backend. Use that for exact fields; this guide covers the conventions.

## Authentication

Send `Authorization: Bearer <token>`. Tokens come from:

| Who | Endpoint |
|---|---|
| Member | `POST /auth/member/login` (gym code, phone, PIN) |
| Owner or trainer | `POST /auth/staff/login` (gym code, email, password) |
| Veltrix team | `POST /auth/platform/login` (email, password, and `code` once two-step sign-in is on; answers 428 when the code is needed) |
| New member | `POST /auth/join` |

`GET /auth/me` returns the signed-in person, their gym, features, simple-UI flag and `support_session`. A 401 means the session ended; the app returns to sign-in.

## Route groups

| Prefix or router | Purpose | Who |
|---|---|---|
| `auth` | sign-in, join, gym lookup, gym logo and manifest (public), `me`, UI mode | all |
| `gym` | settings, packages (plans), offers, quotes, locations, team | owner (read: all) |
| `members` | list, add, detail, measurements, photo, reset PIN, erase, staff, renewals | owner, trainer (no money) |
| `billing` | payments, invoices, PDF, WhatsApp invoice link, Razorpay order and webhook | owner; members see their own |
| `dashboard` | owner dashboard (revenue, activity mix, KPIs) | owner, trainer (no money) |
| `attendance`, `shifts`, `rewards`, `play` | floor, shifts, rewards, levels | per gym module switches |
| `shop` | `GET /shop/items`, `/shop/sections`; members: `POST /shop/orders`, `GET /shop/orders/mine`, `POST /shop/orders/{id}/cancel`; staff: `GET /shop/orders`, `/shop/orders/open-count`, `POST /shop/orders/{id}/close` (method cash, upi or card), `/decline`; owner: `/shop/inventory` | open when any shelf (store, supplements, cafe, marketplace) is on for the gym; `POST /shop/checkout` was removed |
| `pay` | `GET /gym/pay` (any signed-in user), `PUT /gym/pay`, `PUT` and `DELETE /gym/pay/qr` (owner) | the gym's UPI ID and scanner image |
| offers | `/gym/offers` | needs the `promotions` module |
| delete | `DELETE /gym/plans/{id}` (409 once sold), `/gym/offers/{id}`, `/shop/inventory/{id}`, `/gym/rewards/{id}` (409 while a member is waiting for it), `/gym/challenges/{id}`; Veltrix team: `DELETE /platform/gyms/{id}` with `{"confirm_code": "<gym code>"}`, only for a Closed gym | owner only, except the last one |
| `coaching`, `coach` | plans, check-ins, messages, 30-day refresh | members, trainers |
| `notifications` | WhatsApp messages and jobs | internal |
| `platform` | gyms, lifecycle, payments, modules, tracker, overview, monitoring, impersonate | Veltrix team only |
| `branding` | logo upload for a gym or by the Veltrix team | owner, Veltrix team |

Jobs (`/jobs/...`) need the `X-Job-Secret` header. `/health` and `/ready` are public.

## Conventions

- Money: API fields ending `_inr` are whole rupees; `_paise` are paise.
- Dates are ISO `YYYY-MM-DD`; timestamps are ISO with time zone. Gym days are in the gym's own time zone.
- Errors: `{"detail": "plain sentence"}` with a normal status. Validation errors (422) list the fields. 402 means the feature is part of Pro; 403 means not allowed or switched off for this gym; 409 means a rule blocked it (for example, PT needs an active membership).
- Every response carries `X-Request-ID`. Quote it when reporting a problem.
- Lists that can grow take `limit` and `offset` where the endpoint documents them.
- Rate limits: sign-in is throttled (see Security.md). Other endpoints rely on host-level limits; add a gateway limit before a public launch.

## Versioning

The API is not versioned yet. Changes are additive; breaking changes need a new path and a note in the release notes. The `VERSION` constant in `main.py` is shown by `/health`.
