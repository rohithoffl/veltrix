-- Veltrix product tiers. 'free' gets the core gym tools and a basic workout plan;
-- 'pro' adds personalised AI plans, meals, coaching, check-ins, chat, contest prep and full analytics.
-- pro_until: when a Pro trial or subscription ends (null = no end date). After it, the gym is Free again.
alter table tenants add column tier text not null default 'free' check (tier in ('free', 'pro'));
alter table tenants add column pro_until date;
update tenants set tier = 'pro' where platform_plan in ('pro', 'demo', 'starter', 'trial');
update tenants set pro_until = (now() at time zone timezone)::date + 14 where platform_plan = 'trial';
