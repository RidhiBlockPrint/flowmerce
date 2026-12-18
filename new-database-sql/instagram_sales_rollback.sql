-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_sales.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the two read-only views of Instagram > Sales. They hold no data of their own (they only count the Sync
-- job's orders), so nothing is lost and no backup is needed. Switch INSTAGRAM_SALES off first; the page then says
-- it is switched off instead of saying the views are missing.
-- =====================================================================================

begin;

drop view if exists flowmerce.ig_visit_pages;
drop view if exists flowmerce.ig_visit_daily;

notify pgrst, 'reload schema';

commit;
