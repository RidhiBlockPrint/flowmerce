-- =====================================================================================
-- Flowmerce · new database · UNDO ads_media.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.ads_ad_media with every row in it (which images and videos each ad uses, and their size).
-- Nothing else is touched. Ads › Checks then says its shape checks are waiting again.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_ad_media;

notify pgrst, 'reload schema';

commit;
