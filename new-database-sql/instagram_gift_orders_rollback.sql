-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_gift_orders.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the read-only view ig_gift_stock and the gift-order table WITH EVERY ROW IN IT (test gift orders only: nothing was sent to Amazon, and no address
-- was ever stored). The gift rounds and their history lines ("Test gift order ... made") stay.
--
-- Before running it:
--   1. Switch INSTAGRAM_GIFT_ORDERS off.
--   2. Back up: select * from flowmerce.ig_gift_order; (copy the rows out).
--   3. Dry run, the rows it would remove (run alone, it changes nothing):
--        select state, count(*) from flowmerce.ig_gift_order group by state;
-- =====================================================================================

begin;

drop view if exists flowmerce.ig_gift_stock;
drop table if exists flowmerce.ig_gift_order;

notify pgrst, 'reload schema';

commit;
