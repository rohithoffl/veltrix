# Database

PostgreSQL 16 (Supabase in production). One database, many gyms ("tenants"), separated by `tenant_id` on every row.

## Migrations

Numbered SQL files in `backend/app/migrations/`, applied once each at start-up (recorded in a table), under an advisory lock so two instances never race.

| File | Adds |
|---|---|
| 0001 initial | tenants, users, plans, subscriptions, payments, invoices, attendance, workouts, coaching, messages |
| 0002 row level security | RLS on the first tables |
| 0003 tiers | Free / Pro |
| 0004 offers and WhatsApp | offers, notifications |
| 0005 gym theme | colour scheme per gym |
| 0006 trainers, streaks, store | shifts, inventory, streaks |
| 0007 onboarding and gamification | profiles, photos, badges, rewards |
| 0008 levels, records, challenges | XP, personal records, challenges |
| 0009 activities, PT, GST, modules | activity label on packages, PT sessions, per-package GST, per-gym module switches |
| 0010 gym branding | gym logo |
| 0011 platform lifecycle | trial / subscribed / suspended / closed, Veltrix payments |
| 0012 monitoring | daily usage, uptime checks, security events, support sessions |
| 0013 member UI mode | auto / simple / full |
| 0014 RLS sweep | RLS on every public table |
| 0015 indexes | extra indexes |
| 0018 facilities | `facilities` (steam, sauna... a gym offers), `plan_facilities` (what each package includes: visit count or unlimited, counted per package, month, week or day, optional "use within N days" window), `facility_visits` (one row per visit, `undone` flag instead of deleting) |
| 0019 leads | `leads` (people who enquired: encrypted phone with a lookup hash, stage, next follow-up, source, link to the member they became), `lead_events` (their timeline) |
| 0017 Veltrix invoices | `veltrix_invoices` (what Veltrix bills a gym), `veltrix_business` (Veltrix's own details, one row), `veltrix_invoice_counters` (serial per financial year) |
| 0016 store requests, UPI | `store_orders` (member requests: requested, closed, cancelled), `inventory_items.section` (store, supplements, cafe, marketplace), `tenants.upi_id` and `upi_name`, `gym_pay_qr` (owner scanner image) |

## Main tables

- `tenants` (a gym): code, name, theme, tier, lifecycle, trial and paid dates, GST settings, module overrides.
- `users`: role (admin, trainer, member), name, email, phone (hash, encrypted, last four), sign-in hash, `token_version`, consent, UI mode.
- `membership_plans`: kind (membership, pt, activity), price, duration, bonus, `activity`, `gst_rate`, `sessions`.
- `subscriptions`: what a member currently holds, with start and end dates and, for PT, the trainer.
- `payments`, `invoices`, `invoice_counters`: money in paise, GST frozen, sequential numbers per gym and financial year.
- `attendance_sessions`, `workout_logs`, `member_streaks`, `xp_events`, `personal_records`, `member_badges`, `challenges`, `challenge_completions`: floor and play.
- `member_profiles`, `body_measurements`, `member_photos`, `coaching_plans`, `checkins`, `messages`, `contest_preps`, `coach_assignments`, `pt_logs`: coaching.
- `trainer_shifts`, `inventory_items`, `rewards`, `member_rewards`, `offers`, `notifications`.
- Facilities (module `facilities`): `facilities`, `plan_facilities`, `facility_visits`.
- Leads (module `leads`): `leads`, `lead_events`.
- Platform: `platform_admins`, `platform_payments`, `veltrix_invoices`, `veltrix_business`, `veltrix_invoice_counters`, `gym_logos`, `usage_daily`, `uptime_checks`, `security_events`, `impersonations`, `audit_log`, `login_attempts`.

## Rules

- Every tenant table has `tenant_id uuid not null references tenants(id) on delete cascade`.
- RLS is enabled everywhere; no policies; the app role owns the tables.
- Unique indexes enforce one phone, one email and one member code per gym.
- Pooling: the app uses the Supabase transaction pooler. Keep the app region and the database region close (a Singapore app talking to an EU database adds ~150 ms to every query).
- Reads select only the columns they need. Lists are paginated.

## Data lifecycle

- Security events are deleted after 180 days, uptime checks after 60 (daily job).
- A member can be erased by the owner (`POST /members/{id}/erase`). Personal and health data is deleted, the account is anonymised, payments and invoices remain.
- Backups: free Supabase has daily backups for a short window only. Export before every release (see DEPLOY.md).
