-- Each gym's colour scheme: a preset key, or 'custom' with two colours of its own.
alter table tenants add column theme text not null default 'veltrix';
alter table tenants add column theme_a text not null default '' check (theme_a = '' or theme_a ~ '^#[0-9a-f]{6}$');
alter table tenants add column theme_b text not null default '' check (theme_b = '' or theme_b ~ '^#[0-9a-f]{6}$');
