-- Gym logos. Stored re-encoded (the server never keeps the uploaded bytes), one small PNG and one WebP.
create table gym_logos (
  tenant_id uuid primary key references tenants(id) on delete cascade,
  png bytea not null,
  webp bytea not null,
  etag text not null,
  updated_by text not null default '',
  updated_at timestamptz not null default now()
);
alter table gym_logos enable row level security;

-- Invoices remember how the buyer's membership period reads, so an old invoice never changes.
alter table invoices add column period_from date;
alter table invoices add column period_to date;
alter table invoices add column plan_name text not null default '';
alter table invoices add column share_token_version integer not null default 0;
