-- =====================================================================================
-- Flowmerce · new database · UNDO run_log_insert.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts back flowmerce.sync_runs_insert() exactly as it was before run_log_insert.sql (copied from the database on
-- 27 Nov 2026): a new run without a status is stored as 'failed' and finished, and its bookmark is dropped.
-- Rows already written are not changed.
-- =====================================================================================

begin;

create or replace function flowmerce.sync_runs_insert()
returns trigger
language plpgsql
security definer
set search_path to ''
as $function$
declare ws uuid := coalesce(new.workspace_id, flowmerce.default_workspace());
begin
  if ws is null then raise exception 'workspace unknown: set flowmerce.workspace_id' using errcode = '22023'; end if;
  insert into flowmerce.sync_run (workspace_id, store_id, source, stream, status, error, triggered_by, started_at, finished_at)
  values (ws, (select s.id from flowmerce.store s where s.workspace_id = ws and s.code = new.store),
          coalesce(new.source, 'unknown'), coalesce(new.kind, 'unknown'),
          case when new.status in ('running','ok','partial','failed','skipped') then new.status else 'failed' end,
          left(new.error, 1000), coalesce(left(new.triggered_by, 120), 'app'),
          coalesce(new.started_at, now()), coalesce(new.finished_at, now()))
  returning id into new.id;
  return new;
end $function$;

commit;

notify pgrst, 'reload schema';

select 'sync_runs_insert put back' as result;
