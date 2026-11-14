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
| `platform_invoices` | Veltrix's invoices to gyms, its business details, WhatsApp links | Veltrix team only (the PDF link needs no sign-in) |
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

## Facilities (steam, sauna...), module `facilities`
Off until the Veltrix team switches the module on for the gym (403 otherwise).

| Call | Notes |
|---|---|
| `GET /gym/facilities` | Staff. Facilities with visits today, total visits and packages using each |
| `POST /gym/facilities`, `PUT /gym/facilities/{id}`, `DELETE /gym/facilities/{id}` | Owner. `{name, active}`. 409 for a duplicate name, or when deleting a facility that has visits |
| `PUT /gym/facilities/plans/{plan_id}` | Owner. Replaces what a package includes: `{items: [{facility_id, count (null = unlimited), period: package/month/week/day, window_days (optional, needs a count)}]}`. `GET /gym/plans` shows each package's `facilities` |
| `GET /gym/facilities/members/{member_id}` | Staff. What the member has left per facility, plus recent visits |
| `POST /gym/facilities/visits` | Staff. `{member_id, facility_id, note}`. 409 with a plain reason when the package does not include it, the package ended, the visits are used, the window ended, or the same visit was recorded in the last 2 minutes |
| `GET /gym/facilities/visits?on=&start=&end=&facility_id=&member_id=` | Staff. Defaults to today; ranges up to 92 days |
| `POST /gym/facilities/visits/{id}/undo` | Owner any time; a trainer only their own entry within 15 minutes. The visit stays in the log, marked undone, and stops counting |
| `GET /gym/facilities/me` | Member. Their own allowances and recent visits |

## Leads and the enquiry form, module `leads`

Off until the Veltrix team switches the module on for the gym (403 otherwise; the public form answers 404). A lead is a person who enquired and has not joined. The phone number is stored like a member's: keyed hash (to spot duplicates) plus an encrypted copy, never plain text.

| Call | Notes |
|---|---|
| `GET /gym/leads/meta` | Staff. Stages, sources, lost reasons, interest choices and the gym's active owner and trainers (for assigning) |
| `GET /gym/leads/summary` | Staff. `{open, new, due_today, overdue}`, used for the menu badge |
| `GET /gym/leads?stage=open\|all\|<stage>&q=&source=&due=today\|overdue\|week&mine=&page=&page_size=` | Staff. Search matches name, last four digits or the full number. Phone is masked in lists |
| `GET /gym/leads/today` | Staff. Open leads due today or overdue, each with a `tel:` link and a WhatsApp link with a ready message |
| `POST /gym/leads/check` | Staff. `{phone}` returns `{lead, member}`: is the number already a lead or already a member |
| `POST /gym/leads` | Staff. `{full_name, phone, source, interest, notes, next_follow_up, assigned_to}`. Follow-up defaults to today, assignee to the person adding. 409 if the number is already a lead, or belongs to a member |
| `GET /gym/leads/{id}` | Staff. Full phone, contact links, assignee, the member it became, and the timeline |
| `PATCH /gym/leads/{id}` | Staff. Any of name, phone, source, interest, notes, `next_follow_up` (null clears it), `assigned_to` (null unassigns). A changed phone is re-checked for duplicates |
| `POST /gym/leads/{id}/log` | Staff. `{kind: call\|whatsapp\|visit\|note, note, next_follow_up}`. A first call or WhatsApp moves New to Contacted. `next_follow_up: null` clears it; leaving it out keeps it |
| `POST /gym/leads/{id}/stage` | Staff. `{stage: new\|contacted\|trial_booked\|trial_done\|lost, lost_reason, note}`. `lost` needs a reason. `joined` is refused: it happens on its own when the person is added as a member |
| `DELETE /gym/leads/{id}` | Owner |
| `GET /gym/leads/stats?days=30` | Owner. Enquiries, joined, conversion, average days to join, by source, by stage, lost reasons |
| `GET /auth/gym/{code}/enquiry` | Public. Gym name, look and the interest choices for the enquiry page |
| `POST /auth/gym/{code}/enquiry` | Public. `{name, phone, interest, message, consent, src, website}`. Needs `consent: true`. `src` tags the channel (instagram, facebook, google, whatsapp, poster, website). `website` is a hidden trap field: when filled, nothing is stored. Always answers the same, so it never reveals whether a number is known. 8 per network and 60 per gym per hour (429) |

Joining: creating a member (`POST /members` or the member's own `POST /auth/join`) with a number that is a lead marks that lead Joined and links it to the member. Erasing the member erases the lead.

## Veltrix invoices to gyms (Veltrix team)

| Call | What it does |
|---|---|
| `GET /platform/business`, `PUT /platform/business` | Veltrix's own details printed on invoices: name, address, phone, email, GSTIN, default GST rate, number prefix (up to 4 letters or digits), UPI ID, bank details, terms. Fields left out stay as they are |
| `POST /platform/gyms/{id}/invoices` | Makes an invoice. Body: `kind` (trial, subscription, setup, other), `lines` (1 to 12 of `description`, `qty`, `unit_price_inr`, optional `sac`), optional `issued_on`, `due_on`, `period_from`, `period_to`, `gst_rate`, `igst`, `notes`, and `bill_to_name`, `bill_to_phone`, `bill_to_address`, `bill_to_gstin` (default to the gym's saved details). Prices are before GST. GST needs Veltrix's GSTIN saved (422 otherwise). Returns `id`, `number`, `total_paise`, `status` and `share` |
| `GET /platform/invoices?status=`, `GET /platform/gyms/{id}/invoices` | Lists (issued, paid or void) |
| `GET /platform/invoices/{id}`, `GET /platform/invoices/{id}.pdf` | One invoice, and its PDF |
| `POST /platform/invoices/{id}/share` | `{url, message, whatsapp_url, expires_in_days}`: a signed link to the PDF (no sign-in, 90 days) and a `wa.me` link to the gym's saved number with the message filled in. 409 for a cancelled invoice |
| `POST /platform/invoices/{id}/revoke-links` | Switches off every link already sent |
| `POST /platform/invoices/{id}/mark-paid` | `{method, reference, paid_on, extend_paid_until}`: records the gym's payment exactly like `POST /platform/gyms/{id}/payments` (so "paid until" moves) and marks the invoice paid |
| `POST /platform/invoices/{id}/void` | `{reason}`: cancels an unpaid invoice and its links. A paid one can't be cancelled (409) |
| `GET /public/veltrix-invoices/{token}.pdf` | The PDF a gym opens from the WhatsApp link; 404 once cancelled, expired or revoked |

An invoice for ₹0 (a free trial) is created already paid. Numbers run `VX/26-27/0001` and restart each financial year (April to March).
