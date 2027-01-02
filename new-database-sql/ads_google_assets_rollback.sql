-- =====================================================================================
-- Flowmerce · new database · UNDO ads_google_assets.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.ads_google_line with every row in it (the daily read of the Google ads' lines, pictures and videos).
-- Nothing else is touched. Creative › Google then says its figures are waiting again.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_google_line;

notify pgrst, 'reload schema';

commit;
