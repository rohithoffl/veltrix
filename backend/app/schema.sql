-- Every business table carries tenant_id. Every query filters by the tenant in the user's token.

create table if not exists tenants (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  membership_price_inr integer not null default 1500,
  created_at timestamptz not null default now()
);

create table if not exists users (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  full_name text not null,
  email text not null,
  password_hash text not null,
  role text not null check (role in ('member', 'trainer', 'admin')),
  created_at timestamptz not null default now(),
  unique (tenant_id, email)
);

create table if not exists memberships (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  valid_until date not null
);

create table if not exists inventory_items (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  price_inr integer not null check (price_inr >= 0),
  stock integer not null default 0 check (stock >= 0),
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists orders (
  id uuid primary key,
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  purpose text not null check (purpose in ('fridge_order', 'membership')),
  amount_paise integer not null,
  currency text not null default 'INR',
  razorpay_order_id text unique,
  status text not null default 'created',
  items jsonb not null default '[]'::jsonb,
  payment_id text,
  created_at timestamptz not null default now(),
  paid_at timestamptz
);

create table if not exists gym_locations (
  tenant_id uuid primary key references tenants(id) on delete cascade,
  name text not null,
  latitude double precision not null,
  longitude double precision not null,
  radius_m integer not null default 50
);

create table if not exists attendance_sessions (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  session_date date not null,
  entered_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  left_at timestamptz,
  app_seconds integer not null default 0,
  qualified boolean not null default false,
  unique (user_id, session_date)
);

create table if not exists workout_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  session_date date not null,
  kind text not null check (kind in ('strength', 'cardio', 'hiit', 'other')),
  minutes integer not null check (minutes > 0),
  created_at timestamptz not null default now()
);

create table if not exists member_streaks (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  current_streak integer not null default 0,
  longest_streak integer not null default 0,
  last_qualified_on date
);

create table if not exists trainer_shifts (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  clock_in timestamptz not null default now(),
  clock_out timestamptz
);

create table if not exists pt_assignments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  client_id uuid not null references users(id) on delete cascade,
  unique (trainer_id, client_id)
);

create table if not exists pt_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  client_id uuid not null references users(id) on delete cascade,
  session_date timestamptz not null default now(),
  duration_minutes integer not null check (duration_minutes > 0),
  weight_kg numeric(5, 2),
  notes text not null default ''
);

create index if not exists idx_orders_razorpay on orders (razorpay_order_id);
create index if not exists idx_attendance_tenant_date on attendance_sessions (tenant_id, session_date);
