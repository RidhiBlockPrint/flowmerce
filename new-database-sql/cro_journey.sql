-- =====================================================================================
-- Flowmerce · new database · CRO visitor journey and checkout time
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table (docs/plans/cro-journey.md, owner approved 11 Dec 2026):
--   * flowmerce.cro_journey: one row per store, read, source, split and value.
--       - source 'ga4':     GA4's funnel visit -> viewed a product, in people.
--       - source 'shopify': Shopify's visits, added to cart, reached checkout, completed checkout and the
--                           average minutes to each, in visits (bots left out).
--       - split 'all' (split_value ''), 'device' ('mobile', 'desktop', 'tablet') or 'landing_page'
--         ('/collections/quilts'; the 15 busiest).
--     One read covers the 28 complete days before the store's day of the read (period_from to period_to);
--     saving the same read again overwrites its rows.
-- Read once a day per store only with CRO_JOURNEY_READ=true. Rows older than 90 days are removed by the job.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-11. Undo: cro_journey_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_journey (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  period_from   date not null,                                         -- first day of the 28 (store's own time)
  period_to     date not null,                                         -- last day: the day before the read
  source        text not null check (source in ('ga4', 'shopify')),
  split         text not null check (split in ('all', 'device', 'landing_page')),
  split_value   text not null default '' check (length(split_value) <= 2000),  -- '' for the whole store
  metrics       jsonb not null default '{}',                           -- counts and average seconds as read
  read_at       timestamptz not null default now(),
  primary key (store_id, period_to, source, split, split_value),
  check (period_from <= period_to)
);

comment on table flowmerce.cro_journey is
  'Flowmerce CRO visitor journey: GA4''s product step and Shopify''s cart to order, per store, device and landing page.';

alter table flowmerce.cro_journey enable row level security;
revoke all on flowmerce.cro_journey from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_journey to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_journey'
group by table_name;
