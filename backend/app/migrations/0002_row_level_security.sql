-- Supabase exposes the public schema through its REST API. The app talks to Postgres directly as the
-- table owner, which bypasses RLS, so enabling RLS with no policies blocks REST access without
-- affecting the app.
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end $$;
