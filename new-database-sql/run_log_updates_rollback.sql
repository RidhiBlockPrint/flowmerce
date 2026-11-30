-- =====================================================================================
-- Flowmerce · new database · UNDO run_log_updates.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
--   * removes the trigger fm_sync_runs_update from the view flowmerce.sync_runs, and its function
--     (updates through the view are refused again, as before)
--   * the corrected run row of the first Amazon copy keeps its corrected values (ok, with its row count)
-- =====================================================================================

begin;

drop trigger if exists fm_sync_runs_update on flowmerce.sync_runs;
drop function if exists flowmerce.fm_sync_runs_update();

notify pgrst, 'reload schema';

commit;

select 'run log update trigger removed' as result;
