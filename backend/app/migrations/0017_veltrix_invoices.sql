-- Invoices that Veltrix issues to a gym (trial, subscription, setup and so on), and Veltrix's own business details.

-- One row of Veltrix's own details, printed on every invoice it issues. The Veltrix team edits it.
create table veltrix_business (
  id smallint primary key default 1 check (id = 1),
  name text not null default 'Veltrix',
  address text not null default '',
  phone text not null default '',
  email text not null default '',
  gstin text not null default '',
  gst_rate numeric(5, 2) not null default 18 check (gst_rate >= 0 and gst_rate <= 28),
  invoice_prefix text not null default 'VX',
  upi_id text not null default '',
  bank_details text not null default '',
  terms text not null default '',
  updated_at timestamptz not null default now()
);
insert into veltrix_business (id) values (1);
alter table veltrix_business enable row level security;

-- Invoice numbers restart every financial year (April to March) and never skip: the counter moves inside the
-- same transaction that creates the invoice.
create table veltrix_invoice_counters (
  fy text primary key,
  last_no integer not null
);
alter table veltrix_invoice_counters enable row level security;

-- Veltrix's own tax records. The gym link is "set null", not "cascade": deleting a gym must not erase an invoice
-- Veltrix has issued, so the bill-to details are copied onto the invoice.
create table veltrix_invoices (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid references tenants(id) on delete set null,
  number text not null unique,
  kind text not null default 'subscription' check (kind in ('trial', 'subscription', 'setup', 'other')),
  issued_on date not null,
  due_on date,
  period_from date,
  period_to date,
  bill_to_name text not null,
  bill_to_phone text not null default '',
  bill_to_address text not null default '',
  bill_to_gstin text not null default '',
  lines jsonb not null,                       -- [{description, sac, qty, unit_price_inr, amount_paise}]
  taxable_paise integer not null check (taxable_paise >= 0),
  gst_rate numeric(5, 2) not null default 0 check (gst_rate >= 0 and gst_rate <= 28),
  igst boolean not null default false,
  tax_paise integer not null default 0 check (tax_paise >= 0),
  total_paise integer not null check (total_paise >= 0),
  notes text not null default '',
  seller jsonb not null,                      -- Veltrix's details as they were on the day it was issued
  status text not null default 'issued' check (status in ('issued', 'paid', 'void')),
  paid_on date,
  payment_id uuid references platform_payments(id) on delete set null,
  void_reason text not null default '',
  share_token_version integer not null default 0,
  created_by text not null default '',
  created_at timestamptz not null default now()
);
create index veltrix_invoices_tenant on veltrix_invoices (tenant_id, issued_on desc);
create index veltrix_invoices_status on veltrix_invoices (status, issued_on desc);
alter table veltrix_invoices enable row level security;
