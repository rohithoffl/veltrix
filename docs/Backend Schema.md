# Backend Schema

Companion to `Database.md`. This is the shape of the data as of migration 0018. The migration files are the source of truth; generate the live schema with `pg_dump --schema-only` when you need every column.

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
tenants 0..1 ── * veltrix_invoices (gym link is "set null": Veltrix keeps an invoice after the gym is deleted)
veltrix_invoices 0..1 ── 1 platform_payments (set when the invoice is marked paid)
veltrix_business (one row), veltrix_invoice_counters (one row per financial year)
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

**facilities**: `name` (unique per gym, case-insensitive), `active`. **plan_facilities**: `plan_id` + `facility_id` (primary key), `allowance_count` (null = unlimited, 1 to 1000), `period` (package | month | week | day), `window_days` (null = no limit). **facility_visits**: `facility_id`, `member_id`, `subscription_id` (the package that granted it; set null if removed), `visited_at`, `visited_on` (the gym's local date), `recorded_by`, `undone`, `note`. A visit counts against the subscription that granted it. Facilities with visits cannot be deleted, only switched off. Erasing a member deletes their visits.

**leads** (module `leads`): `full_name`, `phone_hash` (keyed hash; unique per gym, so a number is one lead), `phone_enc` (encrypted), `phone_last4`, `source`, `interest`, `notes`, `stage` (new | contacted | trial_booked | trial_done | joined | lost), `lost_reason`, `next_follow_up`, `assigned_to`, `created_by` (null for the public form), `member_id` (set when the lead joins; set null if the member row goes), `consent_at` (public form), `last_contact_at`, `converted_at`. **lead_events**: the timeline, `kind` (created | call | whatsapp | visit | note | stage | reenquired | joined), `body`, `from_stage`, `to_stage`, `actor_id`. Erasing a member deletes the lead linked to them.

**veltrix_invoices** (what Veltrix bills a gym): `number` (unique, `VX/26-27/0001`: prefix, financial year, serial), `kind` (trial | subscription | setup | other), `issued_on`, `due_on`, `period_from`, `period_to`, bill-to snapshot (`bill_to_name`, `bill_to_phone`, `bill_to_address`, `bill_to_gstin`), `lines` (jsonb: description, sac, qty, unit_price_inr, amount_paise), `taxable_paise`, `gst_rate`, `igst`, `tax_paise`, `total_paise`, `seller` (jsonb copy of Veltrix's details on the day), `status` (issued | paid | void), `paid_on`, `payment_id`, `void_reason`, `share_token_version`, `created_by`. Never edited or deleted, only cancelled.
**veltrix_business**: one row (`id = 1`) with Veltrix's name, address, phone, email, GSTIN, default GST rate, number prefix, UPI ID, bank details and terms.
