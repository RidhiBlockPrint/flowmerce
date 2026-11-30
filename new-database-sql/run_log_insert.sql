-- =====================================================================================
-- Flowmerce · new database · a run Flowmerce starts shows as "running", with its bookmark
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Needs shipping_fixes.sql and run_log_updates.sql to have been run first.
--
-- Why (NEW_DATABASE_COLUMNS_NEEDED.md, B1): Flowmerce writes one row in flowmerce.sync_runs when a job starts (the
-- Amazon sheet copy, the FedEx check) and updates it when the job ends. The view's insert trigger stores every new
-- row as status 'failed', already finished, unless a status is given, and drops the run's bookmark (`cursor`). So
-- while a job runs, the Shipping page shows it as failed, and the bookmark is lost.
--
-- What it does, in one transaction: replaces the function behind that trigger (flowmerce.sync_runs_insert) with the
-- same one plus three changes:
--   1. no status given -> 'running' (was 'failed'); an unknown status is still stored as 'failed'
--   2. a running row is not given a finish time (finished rows still get now() when none is given)
--   3. the bookmark (`cursor`) is kept in sync_run.cursor_after, and rows_read / rows_written / rows_failed are kept
--      when given
-- The trigger itself, the function's owner and its permissions stay as they are. Changes no rows.
-- Written 2026-11-27 (Shipping open items). Undo: run_log_insert_rollback.sql (puts the old function back exactly).
-- =====================================================================================

begin;

create or replace function flowmerce.sync_runs_insert()
returns trigger
language plpgsql
security definer
set search_path to ''
as $function$
declare
  ws uuid := coalesce(new.workspace_id, flowmerce.default_workspace());
  st text := case when new.status is null then 'running'
                  when new.status in ('running','ok','partial','failed','skipped') then new.status
                  else 'failed' end;
begin
  if ws is null then raise exception 'workspace unknown: set flowmerce.workspace_id' using errcode = '22023'; end if;
  insert into flowmerce.sync_run (workspace_id, store_id, source, stream, status, error, triggered_by, started_at,
                                  finished_at, rows_read, rows_written, rows_failed, cursor_after)
  values (ws, (select s.id from flowmerce.store s where s.workspace_id = ws and s.code = new.store),
          coalesce(new.source, 'unknown'), coalesce(new.kind, 'unknown'), st,
          left(new.error, 1000), coalesce(left(new.triggered_by, 120), 'app'),
          coalesce(new.started_at, now()),
          case when st = 'running' then new.finished_at else coalesce(new.finished_at, now()) end,
          coalesce(new.rows_read, 0), coalesce(new.rows_written, 0), new.rows_failed, new.cursor)
  returning id into new.id;
  return new;
end $function$;

commit;

notify pgrst, 'reload schema';

select 'sync_runs_insert' as function,
       position('''running''' in pg_get_functiondef('flowmerce.sync_runs_insert()'::regprocedure)) > 0
         as "new runs start as running",
       position('cursor_after' in pg_get_functiondef('flowmerce.sync_runs_insert()'::regprocedure)) > 0
         as "bookmark kept";
