-- Streaks allow rest days: a streak survives up to this many days in a row without a counted workout.
alter table tenants add column streak_rest_days integer not null default 2 check (streak_rest_days between 0 and 3);

-- Store sales at the desk can be to someone who isn't a member (a walk-in), so a payment may have no member.
alter table payments alter column user_id drop not null;
alter table payments add constraint payments_member_unless_store check (user_id is not null or purpose = 'fridge');
