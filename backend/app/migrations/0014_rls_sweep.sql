-- Safety net: every table in the public schema has row-level security on (no policies, so Supabase's REST API
-- can't read anything; the app connects as the table owner). Re-run on every deploy path, so a table added by a
-- later migration that forgets to enable RLS is still covered.
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end $$;
