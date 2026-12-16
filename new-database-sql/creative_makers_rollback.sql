-- =====================================================================================
-- Flowmerce · new database · UNDO creative_makers.sql
-- Removes flowmerce.creative_ad_maker and every "Made by" in it. Switch CREATIVE_CREATORS off first.
-- Written 2026-12-14.
-- =====================================================================================

begin;
drop table if exists flowmerce.creative_ad_maker;
notify pgrst, 'reload schema';
commit;
