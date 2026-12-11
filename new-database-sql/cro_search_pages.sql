-- =====================================================================================
-- Flowmerce · new database · CRO "Where visitors drop": Google search figures for every page
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner approved 2026-12-08 (docs/plans/cro-drop-points.md): Drop points' "Seen" step used Google search figures
-- for blog pages only (6-10% of the times Google shows our stores). Once a day the CRO job now reads Search
-- Console for EVERY page of each store and keeps one row per Search Console day and page in the existing table
-- flowmerce.cro_behaviour_daily, with source = 'gsc' and metrics = {"Search": {"clicks": n, "impressions": n}}.
-- Measured 2026-12-08: about 420 rows a day for both stores, about 170,000 rows over the 400 days kept.
--
-- Changes:
--   * cro_behaviour_daily.source may now also be 'gsc' (was 'clarity' or 'ga4').
--   * flowmerce.cro_search_by_page(store, from, to): the search figures added up per page for a range, as ONE
--     value ({"/products/x": [clicks, impressions], ...}), so the Drop points page reads each period in one request.
-- No existing row is changed. Nothing is read until CRO_GSC_PAGE_READ=true. The last statement prints a short report.
-- Written 2026-12-08. Undo: cro_search_pages_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.cro_behaviour_daily drop constraint if exists cro_behaviour_daily_source_check;
alter table flowmerce.cro_behaviour_daily
  add constraint cro_behaviour_daily_source_check check (source in ('clarity', 'ga4', 'gsc'));

-- Search figures per page for the Search Console days whose start lies in [p_from, p_to).
create or replace function flowmerce.cro_search_by_page(p_store uuid, p_from timestamptz, p_to timestamptz)
returns jsonb
language sql stable security invoker set search_path = '' as $$
  select coalesce(jsonb_object_agg(t.page_path, jsonb_build_array(t.clicks, t.impressions)), '{}'::jsonb)
  from (select d.page_path,
               sum((d.metrics -> 'Search' ->> 'clicks')::bigint) as clicks,
               sum((d.metrics -> 'Search' ->> 'impressions')::bigint) as impressions
        from flowmerce.cro_behaviour_daily d
        where d.store_id = p_store and d.source = 'gsc'
          and d.window_start >= p_from and d.window_start < p_to
        group by d.page_path) t
$$;

revoke execute on function flowmerce.cro_search_by_page(uuid, timestamptz, timestamptz) from public, anon, authenticated;
grant execute on function flowmerce.cro_search_by_page(uuid, timestamptz, timestamptz) to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select pg_get_constraintdef(oid) as "source rule",
       (select count(*) from flowmerce.cro_behaviour_daily where source = 'gsc') as "search rows"
from pg_constraint
where conname = 'cro_behaviour_daily_source_check';
