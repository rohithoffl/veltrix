-- Trial / paid lifecycle for each gym, and what each gym pays Veltrix.
alter table tenants add column lifecycle text not null default 'trial'
  check (lifecycle in ('trial', 'subscribed', 'suspended', 'closed'));
alter table tenants add column trial_started_on date;
alter table tenants add column trial_ends_on date;
alter table tenants add column subscribed_on date;
alter table tenants add column monthly_fee_inr integer not null default 0 check (monthly_fee_inr >= 0);
alter table tenants add column paid_until date;

-- Existing gyms: those on a Veltrix plan other than "trial" are treated as subscribed.
update tenants set lifecycle = case when platform_plan = 'trial' then 'trial' else 'subscribed' end,
  trial_started_on = created_at::date,
  trial_ends_on = case when platform_plan = 'trial' then pro_until else null end,
  subscribed_on = case when platform_plan = 'trial' then null else created_at::date end;

create table platform_payments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  amount_inr integer not null check (amount_inr > 0),
  paid_on date not null,
  period_from date,
  period_to date,
  method text not null default 'bank' check (method in ('bank', 'upi', 'cash', 'card', 'razorpay', 'other')),
  reference text not null default '',
  note text not null default '',
  recorded_by text not null default '',
  created_at timestamptz not null default now()
);
create index platform_payments_tenant on platform_payments (tenant_id, paid_on desc);
alter table platform_payments enable row level security;

create index tenants_lifecycle on tenants (lifecycle);
