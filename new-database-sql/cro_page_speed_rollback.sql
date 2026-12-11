-- =====================================================================================
-- Flowmerce · new database · UNDO cro_page_speed.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Switch CRO_LAB_TEST_READ and CRO_CRUX_READ off first (locally and on the Droplet), or the CRO job reports
-- "failed" for those reads. Deletes the table and every stored lab test and visitor report row. Google keeps no
-- history of our lab tests, so those are gone for good; the visitor report is read again for its latest 28 days.
-- No other table is touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.cro_page_speed;

notify pgrst, 'reload schema';

commit;
