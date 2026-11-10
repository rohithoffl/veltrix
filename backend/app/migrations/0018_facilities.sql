-- Facilities a gym offers inside its packages (steam, sauna, ice bath, ...), and a log of who used them.
-- The whole feature is switched on per gym by the Veltrix team (module "facilities"); the tables sit empty otherwise.

create table facilities (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null check (length(btrim(name)) between 1 and 60),
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create unique index facilities_tenant_name on facilities (tenant_id, lower(btrim(name)));
alter table facilities enable row level security;

-- What one package includes. No row = the package does not include the facility.
--   allowance_count  how many visits the member gets (null = unlimited)
--   period           what the count is measured over: the whole package, each calendar month, each week (Mon-Sun) or each day
--   window_days      optional: the allowance must be used within this many days of the first visit (null = no limit)
create table plan_facilities (
  plan_id uuid not null references membership_plans(id) on delete cascade,
  facility_id uuid not null references facilities(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  allowance_count integer check (allowance_count is null or allowance_count between 1 and 1000),
  period text not null default 'package' check (period in ('package', 'month', 'week', 'day')),
  window_days integer check (window_days is null or window_days between 1 and 3660),
  primary key (plan_id, facility_id)
);
create index plan_facilities_facility on plan_facilities (facility_id);
create index plan_facilities_tenant on plan_facilities (tenant_id);
alter table plan_facilities enable row level security;

-- One row per visit. The subscription link is "set null": a visit is still a true record if the package is later removed.
create table facility_visits (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  facility_id uuid not null references facilities(id),
  member_id uuid not null references users(id) on delete cascade,
  subscription_id uuid references subscriptions(id) on delete set null,
  visited_at timestamptz not null default now(),
  visited_on date not null,                  -- the gym's local date, so "per day" and "per month" follow the gym's clock
  recorded_by uuid references users(id) on delete set null,
  undone boolean not null default false,
  note text not null default ''
);
create index facility_visits_member on facility_visits (member_id, facility_id, visited_on desc);
create index facility_visits_sub on facility_visits (subscription_id) where subscription_id is not null;
create index facility_visits_tenant_day on facility_visits (tenant_id, visited_on desc);
create index facility_visits_facility on facility_visits (facility_id);
create index facility_visits_recorder on facility_visits (recorded_by) where recorded_by is not null;
alter table facility_visits enable row level security;
