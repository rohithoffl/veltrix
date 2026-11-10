-- Indexes for foreign keys and dashboard reads that had none. Plain (not CONCURRENTLY) because migrations run
-- inside a transaction at start-up; at launch-size tables each takes milliseconds. For a large existing table,
-- create the index CONCURRENTLY by hand first, and this statement becomes a no-op (IF NOT EXISTS).
create index if not exists pt_logs_tenant_date on pt_logs (tenant_id, session_date desc);
create index if not exists member_profiles_tenant on member_profiles (tenant_id);
