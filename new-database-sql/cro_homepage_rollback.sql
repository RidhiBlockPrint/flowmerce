-- =====================================================================================
-- Flowmerce · new database · UNDO cro_homepage.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Switch CRO_HOMEPAGE_READ off first (locally and on the Droplet), or the weekly homepage read reports "failed".
-- Deletes both tables: every stored homepage read and our homepage's weekly figures. The brands' homepages and our
-- GA4 and Clarity figures stay where they are, so a later read starts again from that week. No other table is touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.cro_homepage_idea;
drop table if exists flowmerce.cro_homepage_read;

notify pgrst, 'reload schema';

commit;
