-- Extra activities (zumba, swimming, ...), PT as an add-on with session tracking, per-package GST,
-- and per-gym module switches that the Veltrix team controls.

-- ---------------------------------------------------------------- package kinds
alter table membership_plans drop constraint if exists membership_plans_kind_check;
alter table membership_plans add constraint membership_plans_kind_check
  check (kind in ('membership', 'pt', 'activity')) not valid;
alter table membership_plans validate constraint membership_plans_kind_check;

alter table subscriptions drop constraint if exists subscriptions_kind_check;
alter table subscriptions add constraint subscriptions_kind_check
  check (kind in ('membership', 'pt', 'activity')) not valid;
alter table subscriptions validate constraint subscriptions_kind_check;

alter table payments drop constraint if exists payments_purpose_check;
alter table payments add constraint payments_purpose_check
  check (purpose in ('membership', 'pt', 'activity', 'fridge', 'other')) not valid;
alter table payments validate constraint payments_purpose_check;

-- ---------------------------------------------------------------- activity label and PT sessions
-- `activity` is the owner's label for an activity package ("Zumba", "Swimming", "MMA"). Empty for the others.
alter table membership_plans add column activity text not null default '' check (length(activity) <= 40);
-- Number of one-to-one sessions a PT package includes (null = not counted).
alter table membership_plans add column sessions integer check (sessions is null or sessions between 1 and 400);

alter table subscriptions add column activity text not null default '';
alter table subscriptions add column sessions_total integer;
alter table subscriptions add column trainer_id uuid references users(id) on delete set null;
create index subscriptions_trainer on subscriptions (trainer_id) where trainer_id is not null;

-- ---------------------------------------------------------------- GST per package, frozen on each sale
-- null on a package means "use the gym's default rate".
alter table membership_plans add column gst_rate numeric(4, 2) check (gst_rate is null or (gst_rate >= 0 and gst_rate <= 28));
-- The rate actually applied to a payment, so later edits to a package never change past invoices.
alter table payments add column gst_rate numeric(4, 2);

-- ---------------------------------------------------------------- per-gym module switches
-- {"store": false, "activities": true, ...}. A key present here wins over what the tier includes.
alter table tenants add column modules jsonb not null default '{}'::jsonb;
