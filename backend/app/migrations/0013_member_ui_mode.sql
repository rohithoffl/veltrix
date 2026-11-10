-- 'auto' shows the simple screens to members aged 40 and over; a member (or the front desk) can pick either way.
alter table users add column ui_mode text not null default 'auto' check (ui_mode in ('auto', 'simple', 'full'));
