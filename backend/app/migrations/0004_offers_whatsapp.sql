-- Packages, offers and WhatsApp notifications.

-- ---------------------------------------------------------------- packages
-- A plan lasts either a number of calendar months (duration_months) or a number of days.
-- duration_days is kept for day-based plans and as an approximate length for sorting.
alter table membership_plans add column duration_months integer check (duration_months between 1 and 36);
alter table membership_plans add column bonus_months integer not null default 0 check (bonus_months between 0 and 24);
alter table membership_plans add column bonus_days integer not null default 0 check (bonus_days between 0 and 365);
alter table membership_plans add column benefits text[] not null default '{}';
alter table membership_plans add column description text not null default '';

update membership_plans set duration_months = case duration_days
  when 30 then 1 when 90 then 3 when 180 then 6 when 270 then 9 when 365 then 12 end
where duration_days in (30, 90, 180, 270, 365);

-- ---------------------------------------------------------------- offers
-- Time-limited promotions on top of a plan: extra months or days free, or a discount.
-- plan_ids empty = applies to every membership plan.
create table offers (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  description text not null default '',
  kind text not null check (kind in ('bonus_months', 'bonus_days', 'percent_off', 'flat_off')),
  value integer not null check (value > 0),
  plan_ids uuid[] not null default '{}',
  valid_from date,
  valid_until date,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  check (kind <> 'percent_off' or value <= 90),
  check (valid_until is null or valid_from is null or valid_until >= valid_from)
);
create index offers_tenant on offers (tenant_id);

-- What was actually sold, frozen at the time of sale (an offer may change or end later).
alter table payments add column offer_id uuid references offers(id) on delete set null;
alter table payments add column list_price_inr integer;
alter table payments add column bonus_months integer not null default 0;
alter table payments add column bonus_days integer not null default 0;
alter table subscriptions add column bonus_label text not null default '';
alter table subscriptions add column offer_id uuid references offers(id) on delete set null;

-- ---------------------------------------------------------------- WhatsApp
alter table tenants add column wa_welcome boolean not null default true;
alter table tenants add column wa_renewal boolean not null default true;
alter table tenants add column wa_renewal_days integer not null default 7 check (wa_renewal_days between 1 and 30);
-- Optional: the gym's own WhatsApp Business number. Empty = Veltrix's shared number from the env vars.
alter table tenants add column wa_phone_number_id text not null default '';
alter table tenants add column wa_token_enc text not null default '';

-- Meta requires opt-in. Members agree when joining (or at the desk) and can turn it off in Account.
alter table users add column whatsapp_opt_in boolean not null default false;

create table notifications (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid references users(id) on delete cascade,
  channel text not null default 'whatsapp',
  kind text not null check (kind in ('welcome', 'renewal', 'test')),
  ref text not null default '',          -- what it is about, e.g. the membership end date; stops duplicates
  status text not null check (status in ('sent', 'failed', 'skipped')),
  detail text not null default '',
  provider_id text not null default '',
  created_at timestamptz not null default now()
);
create unique index notifications_once on notifications (user_id, kind, ref) where status = 'sent' and user_id is not null;
create index notifications_tenant on notifications (tenant_id, created_at desc);

alter table offers enable row level security;
alter table notifications enable row level security;
