-- =====================================================================================
-- Flowmerce · new database · UNDO cro_interest.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Switch CRO_INTEREST_READ off first (locally and on the Droplet), or the weekly interest read reports "failed".
-- Deletes the table: every stored week of product views, searches and sales figures. GA4, Search Console and the
-- order copy keep their own data, so a later read fills the last eight weeks again. No other table is touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.cro_interest_week;

notify pgrst, 'reload schema';

commit;
