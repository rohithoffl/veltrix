-- Veltrix schema v1.
-- Every gym-owned table carries tenant_id, and every query filters by the tenant in the caller's token.
-- Money is stored in paise (integer) to avoid rounding errors.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------- platform

create table platform_admins (
  id uuid primary key default gen_random_uuid(),
  email text not null unique,
  full_name text not null,
  password_hash text not null,
  token_version integer not null default 0,
  created_at timestamptz not null default now()
);

create table tenants (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[a-z0-9][a-z0-9-]{2,29}$'),
  name text not null,
  timezone text not null default 'Asia/Kolkata',
  phone text not null default '',
  address text not null default '',
  gstin text not null default '',
  gst_rate numeric(4, 2) not null default 18 check (gst_rate >= 0 and gst_rate <= 28),
  prices_include_gst boolean not null default true,
  invoice_prefix text not null default 'VX' check (invoice_prefix ~ '^[A-Z0-9]{1,8}$'),
  autopilot_plans boolean not null default true,
  next_member_no integer not null default 1,
  active boolean not null default true,
  platform_plan text not null default 'trial',
  platform_notes text not null default '',
  created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------- people

create table users (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  role text not null check (role in ('admin', 'trainer', 'member')),
  member_code text,
  full_name text not null,
  email text,
  phone_hash text,
  phone_enc text,
  phone_last4 text,
  secret_hash text not null,
  secret_kind text not null check (secret_kind in ('password', 'pin')),
  active boolean not null default true,
  token_version integer not null default 0,
  consent_at timestamptz,
  joined_on date not null default current_date,
  last_login_at timestamptz,
  created_at timestamptz not null default now(),
  check (email is not null or phone_hash is not null)
);
create unique index users_tenant_email on users (tenant_id, email) where email is not null;
create unique index users_tenant_phone on users (tenant_id, phone_hash) where phone_hash is not null;
create unique index users_tenant_member_code on users (tenant_id, member_code) where member_code is not null;
create index users_tenant_role on users (tenant_id, role);

create table login_attempts (
  id bigserial primary key,
  key text not null,
  ip text not null,
  success boolean not null,
  created_at timestamptz not null default now()
);
create index login_attempts_key on login_attempts (key, created_at);
create index login_attempts_ip on login_attempts (ip, created_at);

create table audit_log (
  id bigserial primary key,
  tenant_id uuid references tenants(id) on delete cascade,
  actor_id uuid,
  action text not null,
  target text not null default '',
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index audit_log_tenant on audit_log (tenant_id, created_at desc);

-- ---------------------------------------------------------------- plans, subscriptions, money

create table membership_plans (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  kind text not null check (kind in ('membership', 'pt')),
  duration_days integer not null check (duration_days between 1 and 1100),
  price_inr integer not null check (price_inr >= 0),
  active boolean not null default true,
  sort integer not null default 0,
  created_at timestamptz not null default now()
);
create index membership_plans_tenant on membership_plans (tenant_id);

create table payments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  purpose text not null check (purpose in ('membership', 'pt', 'fridge', 'other')),
  method text not null check (method in ('cash', 'upi', 'card', 'bank', 'razorpay')),
  status text not null default 'created' check (status in (
    'created', 'paid', 'amount_mismatch', 'paid_stock_issue', 'refunded', 'refund_failed', 'failed')),
  amount_paise integer not null check (amount_paise >= 0),
  plan_id uuid references membership_plans(id) on delete set null,
  items jsonb not null default '[]'::jsonb,
  description text not null default '',
  reference text not null default '',
  razorpay_order_id text unique,
  razorpay_payment_id text,
  recorded_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now(),
  paid_at timestamptz
);
create index payments_tenant_paid on payments (tenant_id, paid_at);
create index payments_user on payments (user_id, created_at desc);

create table subscriptions (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  plan_id uuid references membership_plans(id) on delete set null,
  plan_name text not null,
  kind text not null check (kind in ('membership', 'pt')),
  starts_on date not null,
  ends_on date not null,
  price_inr integer not null default 0,
  status text not null default 'active' check (status in ('active', 'cancelled')),
  payment_id uuid references payments(id) on delete set null,
  created_at timestamptz not null default now(),
  check (ends_on >= starts_on)
);
create index subscriptions_user on subscriptions (user_id, kind, ends_on desc);
create index subscriptions_tenant_end on subscriptions (tenant_id, kind, ends_on);

create table invoice_counters (
  tenant_id uuid not null references tenants(id) on delete cascade,
  fy text not null,
  last_seq integer not null default 0,
  primary key (tenant_id, fy)
);

create table invoices (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  payment_id uuid not null unique references payments(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  number text not null,
  fy text not null,
  seq integer not null,
  issued_on date not null,
  bill_to_name text not null,
  seller jsonb not null,
  lines jsonb not null,
  gst_rate numeric(4, 2) not null,
  taxable_paise integer not null,
  tax_paise integer not null,
  total_paise integer not null,
  created_at timestamptz not null default now(),
  unique (tenant_id, fy, seq),
  unique (tenant_id, number)
);

-- ---------------------------------------------------------------- gym floor

create table gym_locations (
  tenant_id uuid primary key references tenants(id) on delete cascade,
  name text not null,
  latitude double precision not null,
  longitude double precision not null,
  radius_m integer not null default 60 check (radius_m between 20 and 1000)
);

create table attendance_sessions (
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
create index attendance_tenant_date on attendance_sessions (tenant_id, session_date);

create table workout_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  session_date date not null,
  kind text not null check (kind in ('strength', 'cardio', 'hiit', 'other')),
  minutes integer not null check (minutes between 1 and 300),
  created_at timestamptz not null default now()
);
create index workout_logs_user_date on workout_logs (user_id, session_date);

create table member_streaks (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  current_streak integer not null default 0,
  longest_streak integer not null default 0,
  last_qualified_on date
);

create table trainer_shifts (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  clock_in timestamptz not null default now(),
  clock_out timestamptz
);
create unique index trainer_one_open_shift on trainer_shifts (trainer_id) where clock_out is null;
create index trainer_shifts_tenant on trainer_shifts (tenant_id, clock_in desc);

create table inventory_items (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  category text not null default 'Drinks',
  price_inr integer not null check (price_inr >= 0),
  stock integer not null default 0 check (stock >= 0),
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index inventory_tenant on inventory_items (tenant_id);

-- ---------------------------------------------------------------- coaching

-- One coach per member. A member with no row is coached by the gym's admins.
create table coach_assignments (
  member_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  created_at timestamptz not null default now()
);
create index coach_assignments_trainer on coach_assignments (trainer_id);

create table pt_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  trainer_id uuid not null references users(id) on delete cascade,
  client_id uuid not null references users(id) on delete cascade,
  session_date timestamptz not null default now(),
  duration_minutes integer not null check (duration_minutes between 1 and 300),
  weight_kg numeric(5, 2),
  notes text not null default ''
);
create index pt_logs_client on pt_logs (client_id, session_date desc);

create table member_profiles (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  age integer not null check (age between 14 and 90),
  sex text not null check (sex in ('female', 'male')),
  height_cm numeric(5, 1) not null check (height_cm between 120 and 230),
  weight_kg numeric(5, 1) not null check (weight_kg between 30 and 250),
  goal text not null check (goal in ('lose_fat', 'build_muscle', 'get_stronger', 'stay_fit')),
  experience text not null check (experience in ('beginner', 'intermediate', 'advanced')),
  days_per_week integer not null check (days_per_week between 2 and 6),
  diet text not null check (diet in ('veg', 'eggetarian', 'non_veg', 'jain', 'vegan')),
  conditions text[] not null default '{}',
  pains text[] not null default '{}',
  updated_at timestamptz not null default now()
);

create table coaching_plans (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  version integer not null,
  status text not null check (status in ('needs_review', 'sent', 'superseded', 'discarded')),
  source text not null check (source in ('autopilot', 'coach')),
  engine text not null,
  data jsonb not null,
  flags text[] not null default '{}',
  created_at timestamptz not null default now(),
  sent_at timestamptz,
  sent_by uuid references users(id) on delete set null,
  refresh_due date,
  unique (user_id, version)
);
create index coaching_plans_tenant_status on coaching_plans (tenant_id, status);

create table checkins (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  week_of date not null,
  weight_kg numeric(5, 1) not null check (weight_kg between 30 and 250),
  workouts_done integer not null check (workouts_done between 0 and 14),
  workouts_planned integer not null check (workouts_planned between 0 and 14),
  note text not null default '',
  replied_at timestamptz,
  created_at timestamptz not null default now(),
  unique (user_id, week_of)
);
create index checkins_tenant on checkins (tenant_id, created_at desc);

create table messages (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  member_id uuid not null references users(id) on delete cascade,
  sender_id uuid references users(id) on delete set null,
  sender_kind text not null check (sender_kind in ('member', 'coach', 'system')),
  body text not null check (length(body) between 1 and 4000),
  created_at timestamptz not null default now(),
  read_by_member_at timestamptz,
  read_by_coach_at timestamptz
);
create index messages_thread on messages (member_id, created_at);
create index messages_unread_coach on messages (tenant_id) where read_by_coach_at is null and sender_kind = 'member';

create table contest_preps (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  division text not null,
  show_date date not null,
  activity text not null,
  body_fat numeric(4, 1),
  rules_notes text not null default '',
  schedule jsonb not null default '[]'::jsonb,
  shared_with_member boolean not null default false,
  updated_at timestamptz not null default now()
);
