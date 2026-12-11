-- Flowmerce · new database · undo dhl_tracking.sql: removes flowmerce.dhl_tracking (DHL's saved answers).
-- Run in Supabase → SQL Editor. Also take "dhl" out of NEW_DB_FLOWMERCE_FILLS so Flowmerce stops checking DHL.
begin;
drop table if exists flowmerce.dhl_tracking;
notify pgrst, 'reload schema';
commit;
select 'dhl_tracking removed' as result;
