-- ---------------------------------------------------------------- XP and levels
create table xp_events (
  id bigint generated always as identity primary key,
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  kind text not null check (kind in ('visit', 'counted_day', 'checkin', 'record', 'renewal', 'badge', 'challenge')),
  ref text not null,
  points integer not null check (points > 0),
  created_at timestamptz not null default now(),
  unique (user_id, kind, ref)
);
create index xp_events_user on xp_events (user_id);
create index xp_events_tenant_time on xp_events (tenant_id, created_at desc);

-- Credit what members have already done (same points as services/levels.py).
insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
select tenant_id, user_id, 'visit', session_date::text, 10, entered_at from attendance_sessions
on conflict do nothing;
insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
select tenant_id, user_id, 'counted_day', session_date::text, 15, entered_at from attendance_sessions where qualified
on conflict do nothing;
insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
select tenant_id, user_id, 'checkin', week_of::text, 20, created_at from checkins
on conflict do nothing;
insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
select p.tenant_id, p.user_id, 'renewal', p.id::text, 50, p.paid_at from payments p
where p.status = 'paid' and p.purpose in ('membership', 'pt') and p.user_id is not null
on conflict do nothing;
insert into xp_events (tenant_id, user_id, kind, ref, points, created_at)
select tenant_id, user_id, 'badge', badge, 30, earned_at from member_badges
on conflict do nothing;

-- ---------------------------------------------------------------- personal records
create table personal_records (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  exercise text not null,
  value numeric(7, 2) not null check (value > 0),
  reps integer check (reps between 1 and 100),
  recorded_on date not null,
  is_best boolean not null default false,
  notes text not null default '',
  recorded_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);
create index personal_records_user on personal_records (user_id, exercise, recorded_on desc);

-- ---------------------------------------------------------------- monthly challenges and leaderboard privacy
create table challenges (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  name text not null,
  kind text not null check (kind in ('visits', 'counted_days')),
  target integer not null check (target between 1 and 31),
  starts_on date not null,
  ends_on date not null check (ends_on >= starts_on),
  reward_text text not null default '',
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index challenges_tenant on challenges (tenant_id, starts_on desc);

create table challenge_completions (
  challenge_id uuid not null references challenges(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  tenant_id uuid not null references tenants(id) on delete cascade,
  completed_on date not null,
  primary key (challenge_id, user_id)
);

alter table users add column leaderboard text not null default 'first_name' check (leaderboard in ('first_name', 'hidden'));

-- ---------------------------------------------------------------- trainer scorecard
alter table checkins add column replied_by uuid references users(id) on delete set null;

alter table xp_events enable row level security;
alter table personal_records enable row level security;
alter table challenges enable row level security;
alter table challenge_completions enable row level security;
