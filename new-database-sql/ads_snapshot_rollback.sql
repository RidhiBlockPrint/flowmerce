-- =====================================================================================
-- Flowmerce · new database · UNDO ads_snapshot.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.ads_snapshot with every row in it (the daily 7-day reach, frequency, ThruPlay, ranking and
-- learning-status reads). Nothing else is touched. The Diagnosis page then works without those checks again.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_snapshot;

notify pgrst, 'reload schema';

commit;
