# Backend Schema

Companion to `Database.md`. This is the shape of the data as of migration 0016. The migration files are the source of truth; generate the live schema with `pg_dump --schema-only` when you need every column.

## Entities and relationships

```
tenants (gym) 1 ── * users (admin | trainer | member)
tenants 1 ── * membership_plans (kind: membership | pt | activity)
users (member) 1 ── * subscriptions ── membership_plans
users (member) 1 ── * payments ── 1 invoices
tenants 1 ── * offers
users (member) 1 ── 1 member_profiles, 0..1 member_photos
users (member) 1 ── * body_measurements, checkins, coaching_plans, messages, workout_logs, attendance_sessions
users (trainer) 1 ── * coach_assignments ── users (member)
users (trainer) 1 ── * trainer_shifts, pt_logs (client = member)
tenants 1 ── 0..1 gym_logos
tenants 1 ── * platform_payments, usage_daily, security_events, impersonations
platform_admins (Veltrix team) — separate from users
```

## Key columns worth knowing

**tenants**: `code` (unique), `name`, `active`, `lifecycle` (trial | subscribed | suspended | closed), `trial_started_on`, `trial_ends_on`, `subscribed_on`, `monthly_fee_inr`, `paid_until`, `tier` (free | pro), `pro_until`, `modules` (jsonb overrides), `theme`, `theme_a`, `theme_b`, `gstin`, `gst_rate`, `prices_include_gst`, `invoice_prefix`, `timezone`, `autopilot_plans`, `streak_rest_days`, `platform_notes`.

**users**: `role`, `member_code`, `full_name`, `email`, `phone_hash`, `phone_enc`, `phone_last4`, `secret_hash`, `secret_kind` (password | pin), `active`, `token_version`, `consent_at`, `whatsapp_opt_in`, `ui_mode`, `leaderboard`, `last_login_at`. At least one of email or phone hash is present.

**membership_plans**: `kind`, `name`, `price_inr`, `duration_months` or `duration_days`, `bonus_months`, `bonus_days`, `activity`, `sessions` (PT only), `gst_rate` (null = gym default), `active`, `sort`.

**payments**: amounts in paise, `status` (includes `paid`, `amount_mismatch`, `paid_stock_issue`, `refund_failed`), method, Razorpay ids, `paid_at`.

**invoices**: `number`, `fy`, `seq`, `bill_to_name`, `seller` snapshot, `lines`, `gst_rate`, `taxable_paise`, `tax_paise`, `total_paise`, `plan_name`, `period_from`, `period_to`, `share_token_version`.

**usage_daily**: primary key (`tenant_id`, `day`) with `requests`, `errors`, `slow`, `total_ms`, `max_ms`.

## Constraints that carry business rules

- Unique phone, email and member code per gym.
- One open shift per trainer.
- One check-in per member per week; one attendance row per member per day.
- PT sessions only on `kind = 'pt'` packages.
- RLS enabled on every table.
