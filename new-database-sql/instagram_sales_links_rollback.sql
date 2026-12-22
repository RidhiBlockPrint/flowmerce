-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_sales_links.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the read-only view of "Sales from our own links". It holds no data of its own (it only counts the Sync
-- job's orders), so nothing is lost and no backup is needed. The card then says the view is missing; the rest of
-- Instagram > Sales is unchanged.
-- =====================================================================================

begin;

drop view if exists flowmerce.ig_visit_links;

notify pgrst, 'reload schema';

commit;
