-- Leads: people who have enquired but not joined yet. The whole feature is switched on per gym by the Veltrix team
-- (module "leads"); the tables sit empty otherwise.
--
-- A lead's phone is stored exactly like a member's: phone_hash (keyed HMAC, used to spot a duplicate enquiry or an
-- existing member) and phone_enc (Fernet, decrypted only for gym staff). It is never stored in plain text.

create table leads (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  full_name text not null check (length(btrim(full_name)) between 1 and 100),
  phone_hash text not null,
  phone_enc text not null,
  phone_last4 text not null,
  source text not null default 'walk_in'
    check (source in ('walk_in', 'phone_call', 'instagram', 'facebook', 'google', 'whatsapp', 'poster', 'referral',
                      'website', 'enquiry_form', 'other')),
  interest text not null default '' check (length(interest) <= 80),
  notes text not null default '' check (length(notes) <= 1000),
  stage text not null default 'new'
    check (stage in ('new', 'contacted', 'trial_booked', 'trial_done', 'joined', 'lost')),
  lost_reason text check (lost_reason is null or lost_reason in ('price', 'location', 'timing', 'not_interested', 'no_response', 'other')),
  next_follow_up date,
  assigned_to uuid references users(id) on delete set null,
  created_by uuid references users(id) on delete set null,     -- null when the person filled the public form
  member_id uuid references users(id) on delete set null,      -- set when the lead joins
  consent_at timestamptz,                                      -- set for the public form: they agreed to be contacted
  last_contact_at timestamptz,
  converted_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
-- One lead per phone number per gym: a second enquiry is added to the first lead's timeline instead.
create unique index leads_tenant_phone on leads (tenant_id, phone_hash);
create index leads_tenant_stage on leads (tenant_id, stage, next_follow_up);
create index leads_tenant_created on leads (tenant_id, created_at desc);
create index leads_assigned on leads (assigned_to) where assigned_to is not null;
create index leads_creator on leads (created_by) where created_by is not null;
create index leads_member on leads (member_id) where member_id is not null;
alter table leads enable row level security;

-- The timeline of one lead: calls, messages, notes, stage changes, repeat enquiries, joining.
create table lead_events (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  lead_id uuid not null references leads(id) on delete cascade,
  kind text not null check (kind in ('created', 'call', 'whatsapp', 'visit', 'note', 'stage', 'reenquired', 'joined')),
  body text not null default '' check (length(body) <= 1000),
  from_stage text,
  to_stage text,
  actor_id uuid references users(id) on delete set null,
  created_at timestamptz not null default now()
);
create index lead_events_lead on lead_events (lead_id, created_at desc);
create index lead_events_tenant on lead_events (tenant_id);
create index lead_events_actor on lead_events (actor_id) where actor_id is not null;
alter table lead_events enable row level security;
