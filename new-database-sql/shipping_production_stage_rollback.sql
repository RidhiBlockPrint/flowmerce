-- =====================================================================================
-- Flowmerce · new database · UNDO shipping_production_stage.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the read-only view flowmerce.order_production_stage. No data is lost: the view only reads ERP tables.
-- Run this only after Flowmerce no longer reads the view (or with its switch off), or the In production page
-- shows no production steps.
-- =====================================================================================

begin;

drop view if exists flowmerce.order_production_stage;

notify pgrst, 'reload schema';

commit;

select to_regclass('flowmerce.order_production_stage') is null as "view removed";
