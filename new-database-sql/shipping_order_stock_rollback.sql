-- =====================================================================================
-- Flowmerce · new database · UNDO shipping_order_stock.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the read-only view flowmerce.order_stock. No data is lost: the view only reads other tables.
-- Run this only after Flowmerce no longer reads the view (or with SHIPPING_ORDER_JOURNEY off), or the order
-- journey says the stock could not be read.
-- =====================================================================================

begin;

drop view if exists flowmerce.order_stock;

notify pgrst, 'reload schema';

commit;

select to_regclass('flowmerce.order_stock') is null as "view removed";
