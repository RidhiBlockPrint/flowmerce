-- =====================================================================================
-- Flowmerce · new database · let Flowmerce finish its own run-log rows
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Needs shipping_fixes.sql (sync_runs.cursor and rows_failed) to have been run first.
--
-- Flowmerce writes one row in flowmerce.sync_runs when a job starts (the Amazon sheet copy, the FedEx check, the
-- Shopify poll) and updates it when the job ends: ok or failed, how many rows, any error. The view accepts the
-- first write but refuses the update ("cannot update view sync_runs"), so every run stays "failed" with 0 rows and
-- the Shipping page says the Amazon sheet was never copied.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. a trigger on the view flowmerce.sync_runs that passes updates on to flowmerce.sync_run:
--      status, finished_at, rows_read, rows_written, rows_failed, error, triggered_by, cursor (→ cursor_after).
--      Only added when the view has no update trigger of someone else's.
--   2. corrects the run row of the first Amazon sheet copy (27 Nov): the copy worked (its rows are in
--      mcf_sheet_row, linked to that run) but the row says failed with 0 rows. It is set to ok, with the number of
--      rows linked to it and the time of the last one. Only runs with linked rows, no error and 0 rows written.
--   3. a test: one update through the view, always rolled back.
-- The last statement prints a short report. Undo: run_log_updates_rollback.sql
-- Written 2026-11-27 from the API description, without SQL access: NOT yet run anywhere.
-- =====================================================================================

begin;

create temp table if not exists fm_runlog_report (n serial, step text, result text);
truncate fm_runlog_report;

-- ---------------------------------------------------------------- 1. update trigger
create or replace function flowmerce.fm_sync_runs_update()
returns trigger
language plpgsql
set search_path = ''
as $fn$
begin
  update flowmerce.sync_run r
     set status       = coalesce(new.status, r.status),
         finished_at  = new.finished_at,
         rows_read    = coalesce(new.rows_read, r.rows_read),
         rows_written = coalesce(new.rows_written, r.rows_written),
         rows_failed  = new.rows_failed,
         error        = new.error,
         triggered_by = coalesce(new.triggered_by, r.triggered_by),
         cursor_after = new.cursor
   where r.id = old.id;
  return new;
end
$fn$;
comment on function flowmerce.fm_sync_runs_update() is
  'Flowmerce: passes updates of the view flowmerce.sync_runs on to flowmerce.sync_run (run_log_updates.sql).';
revoke all on function flowmerce.fm_sync_runs_update() from public, anon, authenticated;

do $$
declare
  others text;
begin
  select string_agg(t.tgname, ', ') into others
  from pg_trigger t
  where t.tgrelid = 'flowmerce.sync_runs'::regclass and not t.tgisinternal
    and (t.tgtype & 64) <> 0          -- INSTEAD OF
    and (t.tgtype & 16) <> 0          -- UPDATE
    and t.tgname <> 'fm_sync_runs_update';
  if others is not null then
    raise exception 'flowmerce.sync_runs already has an update trigger (%), so none was added. Nothing was changed.', others;
  end if;
  if exists (select 1 from pg_trigger where tgrelid = 'flowmerce.sync_runs'::regclass and tgname = 'fm_sync_runs_update') then
    insert into fm_runlog_report (step, result) values ('1 update trigger', 'already there (its function was refreshed)');
  else
    create trigger fm_sync_runs_update
      instead of update on flowmerce.sync_runs
      for each row execute function flowmerce.fm_sync_runs_update();
    insert into fm_runlog_report (step, result) values ('1 update trigger', 'added: updates of sync_runs now reach sync_run');
  end if;
end
$$;

-- ---------------------------------------------------------------- 2. correct the first Amazon copy's run row
with linked as (
  select m.sync_run_id, count(*) as n, max(m.imported_at) as last_at
  from flowmerce.mcf_sheet_row m
  where m.sync_run_id is not null
  group by m.sync_run_id
), fixed as (
  update flowmerce.sync_run r
     set status = 'ok', rows_read = l.n, rows_written = l.n, finished_at = l.last_at
    from linked l
   where r.id = l.sync_run_id
     and r.source = 'amazon' and r.stream = 'import'
     and r.status = 'failed' and r.error is null and r.rows_written = 0
  returning r.id, l.n
)
insert into fm_runlog_report (step, result)
select '2 first Amazon copy',
       case when count(*) = 0 then 'nothing to correct'
            else format('%s run(s) set to ok: %s rows', count(*), string_agg(n::text, ', ')) end
from fixed;

-- ---------------------------------------------------------------- 3. test (always rolled back)
do $$
declare
  rid    uuid;
  status text;
  msg    text;
begin
  begin
    select id into rid from flowmerce.sync_runs order by started_at desc limit 1;
    if rid is null then
      raise exception 'fm_test_no_rows';
    end if;
    update flowmerce.sync_runs set error = 'run_log_updates.sql test (rolled back)' where id = rid;
    select r.error into status from flowmerce.sync_run r where r.id = rid;
    raise exception 'fm_test_done:%', coalesce(status, '');
  exception when others then
    msg := sqlerrm;
  end;
  insert into fm_runlog_report (step, result) values ('3 update test',
    case when msg = 'fm_test_done:run_log_updates.sql test (rolled back)' then 'an update through the view reached sync_run (rolled back)'
         when msg = 'fm_test_no_rows' then 'skipped: no run rows yet'
         else 'FAILED: ' || msg end);
end
$$;

notify pgrst, 'reload schema';

commit;

select step, result from fm_runlog_report order by n;
