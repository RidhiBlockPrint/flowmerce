-- =====================================================================================
-- Flowmerce · new database · CRO Site health: Google's lab tests and visitor report
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table (docs/plans/cro-site-health.md, owner approved 10 Dec 2026):
--   * flowmerce.cro_page_speed: one row per website, source, day, page and device.
--       - source 'lab':   Google PageSpeed Insights, once a day for the store's top landing pages
--                         (CRO_LAB_TEST_READ=true): the score, the lab timings and the top fixes.
--       - source 'field': Google's Chrome UX Report for the whole website (page_path = ''), the last
--                         28 days of real Chrome visits (CRO_CRUX_READ=true); `day` is the last day
--                         of those 28 days as Google gives it.
--     A row is kept by website (`site`), so a competitor's website fits later with store_id empty.
--     Saving the same website, source, day, page and device again overwrites that row.
-- Rows older than 400 days are removed by the job. Nothing is read until a switch is on and
-- GOOGLE_SPEED_API_KEY is set. Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-10. Undo: cro_page_speed_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_page_speed (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid references flowmerce.store (id),                  -- empty for a website that is not ours
  site          text not null check (site ~ '^https://[^/]+$'),         -- 'https://ridhiblockprint.com'
  source        text not null check (source in ('lab', 'field')),
  day           date not null,                                         -- lab: the store's day of the test;
                                                                       -- field: the last day of Google's 28 days
  page_path     text not null default '' check (length(page_path) <= 2000),  -- '' = the whole website
  device        text not null check (device in ('mobile', 'desktop')),
  status        text not null check (status in ('ok', 'did_not_finish', 'no_data', 'failed')),
  score         smallint check (score between 0 and 100),              -- lab only: Google's performance score
  metrics       jsonb not null default '{}',                           -- timings as Google gives them
  fixes         jsonb not null default '[]',                           -- lab only: the top fixes, biggest saving first
  message       text,                                                  -- why a test did not finish or failed
  read_at       timestamptz not null default now(),
  primary key (site, source, day, page_path, device)
);

create index if not exists cro_page_speed_store on flowmerce.cro_page_speed (store_id, day);

comment on table flowmerce.cro_page_speed is
  'Flowmerce CRO Site health: Google PageSpeed lab tests per page and Chrome UX Report visitor figures per website.';

alter table flowmerce.cro_page_speed enable row level security;
revoke all on flowmerce.cro_page_speed from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_page_speed to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_page_speed'
group by table_name;
