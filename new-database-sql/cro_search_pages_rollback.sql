-- =====================================================================================
-- Flowmerce · new database · UNDO cro_search_pages.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Switch CRO_GSC_PAGE_READ off first (locally and on Render), or the CRO job reports "failed" for the search read.
-- Deletes every stored Google search row (source = 'gsc'). Search Console keeps 16 months, so a later re-run of
-- cro_search_pages.sql with the switch back on reads them again. Clarity and GA4 rows are not touched.
-- =====================================================================================

begin;

drop function if exists flowmerce.cro_search_by_page(uuid, timestamptz, timestamptz);
delete from flowmerce.cro_behaviour_daily where source = 'gsc';
alter table flowmerce.cro_behaviour_daily drop constraint if exists cro_behaviour_daily_source_check;
alter table flowmerce.cro_behaviour_daily
  add constraint cro_behaviour_daily_source_check check (source in ('clarity', 'ga4'));

notify pgrst, 'reload schema';

commit;
