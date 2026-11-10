-- Monitoring for the Veltrix team: per-gym daily usage, uptime checks and security events.
create table usage_daily (
  tenant_id uuid not null references tenants(id) on delete cascade,
  day date not null,
  requests integer not null default 0,
  errors integer not null default 0,
  slow integer not null default 0,
  total_ms bigint not null default 0,
  max_ms integer not null default 0,
  primary key (tenant_id, day)
);
alter table usage_daily enable row level security;

create table uptime_checks (
  id bigint generated always as identity primary key,
  checked_at timestamptz not null default now(),
  ok boolean not null,
  latency_ms integer,
  detail text not null default ''
);
create index uptime_checks_time on uptime_checks (checked_at desc);
alter table uptime_checks enable row level security;

create table security_events (
  id bigint generated always as identity primary key,
  tenant_id uuid references tenants(id) on delete cascade,
  kind text not null,
  ip text not null default '',
  detail text not null default '' check (length(detail) <= 300),
  created_at timestamptz not null default now()
);
create index security_events_time on security_events (created_at desc);
create index security_events_tenant on security_events (tenant_id, created_at desc);
alter table security_events enable row level security;

-- Support access: a Veltrix admin opening a gym as its owner is always recorded here.
create table impersonations (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  admin_email text not null,
  reason text not null check (length(reason) between 3 and 300),
  created_at timestamptz not null default now()
);
create index impersonations_tenant on impersonations (tenant_id, created_at desc);
alter table impersonations enable row level security;

-- Platform admin two-factor (TOTP). The secret is stored encrypted by the app.
alter table platform_admins add column totp_secret_enc text;
alter table platform_admins add column totp_enabled boolean not null default false;
alter table platform_admins add column totp_last_step bigint;
