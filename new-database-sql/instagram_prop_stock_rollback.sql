-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_prop_stock.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the read-only view flowmerce.ig_prop_stock. No data is lost: the view only reads other tables. The props
-- lists then say "India stock is not connected yet" and work without it.
-- =====================================================================================

begin;

drop view if exists flowmerce.ig_prop_stock;

notify pgrst, 'reload schema';

commit;

select to_regclass('flowmerce.ig_prop_stock') is null as "view removed";
