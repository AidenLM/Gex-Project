-- Applied on 2026-12-09 as migration enable_realtime_application.
-- The web app follows application.status (waiting / queued / evaluated / failed) live.
-- Row level security still decides who receives which rows.
alter publication supabase_realtime add table public.application;
alter table public.application replica identity full;
