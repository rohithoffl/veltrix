-- ---------------------------------------------------------------- client onboarding by staff
alter table member_profiles add column notes text not null default '';

create table body_measurements (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  measured_on date not null,
  height_cm numeric(5, 1) check (height_cm between 100 and 250),
  weight_kg numeric(5, 1) check (weight_kg between 25 and 300),
  body_fat_pct numeric(4, 1) check (body_fat_pct between 2 and 70),
  chest_cm numeric(5, 1) check (chest_cm between 40 and 200),
  waist_cm numeric(5, 1) check (waist_cm between 40 and 200),
  hips_cm numeric(5, 1) check (hips_cm between 40 and 200),
  arm_cm numeric(5, 1) check (arm_cm between 10 and 80),
  thigh_cm numeric(5, 1) check (thigh_cm between 20 and 120),
  notes text not null default '',
  recorded_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);
create index body_measurements_user on body_measurements (user_id, measured_on desc);

create table member_photos (
  user_id uuid primary key references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  mime text not null check (mime in ('image/jpeg', 'image/png', 'image/webp')),
  content bytea not null,
  taken_by uuid references users(id) on delete set null,
  updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------- streaks: rest days per 7 days, freezes
alter table member_streaks add column start_on date;
alter table member_streaks add column keep_by date;
alter table member_streaks add column freeze_from date;
alter table member_streaks add column freezes integer not null default 0 check (freezes between 0 and 2);
alter table member_streaks add column freeze_progress integer not null default 0;
alter table member_streaks add column recent jsonb not null default '[]'::jsonb;
update member_streaks ms set start_on = ms.last_qualified_on,
  keep_by = ms.last_qualified_on + (select t.streak_rest_days + 1 from tenants t where t.id = ms.tenant_id)
where ms.last_qualified_on is not null;

-- ---------------------------------------------------------------- badges and rewards
create table member_badges (
  user_id uuid not null references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  badge text not null,
  earned_at timestamptz not null default now(),
  primary key (user_id, badge)
);

create table rewards (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  kind text not null check (kind in ('streak', 'visits')),
  threshold integer not null check (threshold between 1 and 1000),
  gift text not null check (gift in ('store_item', 'custom')),
  gift_text text not null default '',
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index rewards_tenant on rewards (tenant_id);

create table member_rewards (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  reward_id uuid not null references rewards(id) on delete cascade,
  cycle text not null,
  earned_on date not null,
  status text not null default 'earned' check (status in ('earned', 'given')),
  given_at timestamptz,
  given_by uuid references users(id) on delete set null,
  item_id uuid references inventory_items(id) on delete set null,
  item_name text not null default '',
  unique (reward_id, user_id, cycle)
);
create index member_rewards_open on member_rewards (tenant_id, status);

-- Every gym starts with the 90-day streak reward; owners can change or add rewards.
insert into rewards (tenant_id, name, kind, threshold, gift, gift_text)
select id, '90-day streak', 'streak', 90, 'store_item', 'Any one item from the gym store, free' from tenants;

alter table body_measurements enable row level security;
alter table member_photos enable row level security;
alter table member_badges enable row level security;
alter table rewards enable row level security;
alter table member_rewards enable row level security;
