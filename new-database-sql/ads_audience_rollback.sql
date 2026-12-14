-- =====================================================================================
-- Flowmerce · new database · UNDO ads_audience.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.ads_audience with every row in it (the daily 30-day age, gender and placement reads from
-- Meta). Nothing else is touched. Ads › Audiences then says its Meta figures are waiting again.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_audience;

notify pgrst, 'reload schema';

commit;
