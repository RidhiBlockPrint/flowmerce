-- =====================================================================================
-- Flowmerce · new database · UNDO creative_tag_details.sql
-- Removes the offer and audience columns of flowmerce.creative_ad_tag and every value saved in them.
-- Switch CREATIVE_TAG_DETAILS off first. All other tags stay.
-- Written 2026-12-22.
-- =====================================================================================

begin;
alter table flowmerce.creative_ad_tag drop column if exists offer;
alter table flowmerce.creative_ad_tag drop column if exists audience;
notify pgrst, 'reload schema';
commit;
