-- =====================================================================================
-- Flowmerce · new database · UNDO cro_journey.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Switch CRO_JOURNEY_READ off first (locally and on the Droplet), or the CRO job reports "failed" for that read.
-- Deletes the table and every stored journey read. GA4 and Shopify keep their own figures, so a later read
-- fills the latest 28 days again. No other table is touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.cro_journey;

notify pgrst, 'reload schema';

commit;
