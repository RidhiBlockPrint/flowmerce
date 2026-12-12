-- =====================================================================================
-- Flowmerce · new database · UNDO cro_offers.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the offers column. The homepage reads themselves stay; the app then saves reads without offers, as before
-- (it checks for the column on every weekly read), and the offers calendar says the column is missing.
-- No other column or table is touched.
-- =====================================================================================

begin;

alter table flowmerce.cro_homepage_read drop column if exists offers;

notify pgrst, 'reload schema';

commit;
