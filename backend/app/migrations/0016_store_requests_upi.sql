-- Store requests (members ask, staff hand over and record the payment), shop sections, and the gym's UPI details.

-- A shop section is one of: store (fridge), supplements, cafe, marketplace. Each is switched on per gym by the Veltrix team.
alter table inventory_items add column section text not null default 'store'
  check (section in ('store', 'supplements', 'cafe', 'marketplace'));

-- A member's request for products. Nothing is charged and stock does not move until staff close it.
create table store_orders (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  member_id uuid not null references users(id) on delete cascade,
  lines jsonb not null,                       -- [{item_id, name, qty, unit_price_inr}] as the member saw them
  total_paise integer not null check (total_paise >= 0),
  note text not null default '',
  status text not null default 'requested' check (status in ('requested', 'closed', 'cancelled')),
  created_at timestamptz not null default now(),
  closed_at timestamptz,
  closed_by uuid references users(id) on delete set null,
  payment_id uuid references payments(id) on delete set null,
  cancelled_by text not null default '' check (cancelled_by in ('', 'member', 'staff'))
);
create index store_orders_open on store_orders (tenant_id, status, created_at desc);
create index store_orders_member on store_orders (member_id, created_at desc);
alter table store_orders enable row level security;

-- Where members pay by scanning. The UPI ID lets the app build a QR with the exact amount filled in; the uploaded
-- image (a GPay, PhonePe or any UPI scanner) is the fallback.
alter table tenants add column upi_id text not null default '';
alter table tenants add column upi_name text not null default '';
create table gym_pay_qr (
  tenant_id uuid primary key references tenants(id) on delete cascade,
  png bytea not null,
  etag text not null,
  updated_at timestamptz not null default now()
);
alter table gym_pay_qr enable row level security;
