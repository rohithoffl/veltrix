# Implementation Plan

## Delivered in this release (on top of v6.4)

Activities on the owner dashboard · PT and activity add-ons · 30-day plan refresh · simple UI for 40+ and plain-language plans · per-gym feature switches · trial, subscription, suspend and close lifecycle · Veltrix overview, per-gym tracker and monitoring · gym branding with fixed Veltrix credit · per-package GST · per-gym invoices with WhatsApp link · Veltrix team editing of every gym setting · support sessions · two-step sign-in for the Veltrix team · security hardening (RLS sweep, password rules, CSP, dependency upgrades) · member erasure · connection and session states · 28 documents.

## Before going live with the first client

1. **Rotate every key** that has appeared in a chat or document (database, Razorpay, Gemini, WhatsApp, `SECRET_KEY`, `DATA_SECRET`).
2. **Align regions**: put the Render service and the Supabase project in the same region (today: Singapore and eu-west-1).
3. Set the new environment variables and GitHub secrets from `DEPLOY.md` (`PUBLIC_API_URL`, `JOBS_SECRET`, `BACKEND_URL`, `PLATFORM_TOKEN_HOURS`, `USAGE_FLUSH_SECONDS`, `SLOW_REQUEST_MS`).
4. Create the Veltrix team account, then remove `PLATFORM_ADMIN_*` and turn on two-step sign-in.
5. **Have a Chartered Accountant confirm the GST rate** for gym services and for each activity, then set it per package.
6. **Have a lawyer review** the documents in `docs/legal` and fill in the placeholders; publish the Privacy Policy and Terms at public links and link them from sign-in.
7. Run the full test suite and a build; test on a low-end Android over a slow network, light and dark, phone, tablet and desktop.
8. Take a database export.

## After the client's advance payment

- Razorpay live keys (KYC), paid Render and Supabase tiers (no sleep, backups), WhatsApp Business API with a real number.
- Add a gateway rate limit and, if traffic needs it, Redis and a job worker.

## Backlog (not started)

Multi-branch gyms · accounting export · native apps · Hindi and regional languages · SMS one-time codes (only if a client insists; authenticator codes are cheaper and safer) · offline queueing for check-ins.

## Definition of done for any change

Tests pass, build passes, no new secrets in code, route has an auth dependency, every new screen handles loading, empty and error, wording is plain, docs updated.
