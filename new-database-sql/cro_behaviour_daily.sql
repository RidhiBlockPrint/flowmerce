-- =====================================================================================
-- Flowmerce · new database · CRO "Where visitors drop", phase 1: Clarity behaviour figures per page
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds TWO tables (docs/plans/cro-drop-points.md, owner approved phase 1 on 2026-12-07):
--   * flowmerce.cro_behaviour_daily: once a day the CRO job reads each store's last 24 hours from Microsoft
--     Clarity (rage clicks, dead clicks, quick backs, scroll depth, engagement time, script errors, traffic)
--     per page, per page x device and per page x channel. Each read is one 24-hour window with its real
--     start and end (UTC); the figures are kept as Clarity sends them, in `metrics`. Phase 2 (built 2026-12-08) adds GA4 rows
--     (source = 'ga4') to the same table.
--   * flowmerce.cro_clarity_call: one row per call to Clarity, so Flowmerce never uses more than 8 of
--     Clarity's 10 calls a day per store.
-- One row per page: a page's URL variants (e.g. with ad tags) are merged before saving (changed 2026-12-07).
-- Pages whose URL variants together have fewer than 5 Clarity visits in the 24 hours are not stored. Rows older than 400 days (calls: 30
-- days) are removed by the job. Nothing is read until CRO_CLARITY_READ=true and a <BRAND>_CLARITY_TOKEN is set.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-07. Undo: cro_behaviour_daily_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_behaviour_daily (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  source        text not null check (source in ('clarity', 'ga4')),
  window_start  timestamptz not null,                                  -- UTC
  window_end    timestamptz not null,
  page_url      text not null check (length(page_url) between 1 and 2000),  -- the page on the store's web address,
                                                                     -- built by Flowmerce (clarity.rows); a source URL over
                                                                     -- 2000 characters is skipped (clarity.MAX_URL_LENGTH)
  page_path     text not null check (length(page_path) between 1 and 2000), -- '/products/x', for joining
  device        text not null default 'all',                           -- 'all' = not split by device
  channel       text not null default 'all',                           -- 'all' = not split by channel
  metrics       jsonb not null default '{}',                           -- {metricName: {figure: value}}
  read_at       timestamptz not null default now(),
  primary key (store_id, source, window_start, page_url, device, channel),
  check (window_start < window_end)
);
create index if not exists cro_behaviour_daily_path
  on flowmerce.cro_behaviour_daily (store_id, source, page_path, window_end);
comment on table flowmerce.cro_behaviour_daily is
  'Flowmerce CRO drop points: behaviour figures per page from Clarity (and later GA4), one 24-hour window per read.';

create table if not exists flowmerce.cro_clarity_call (
  id            bigint generated always as identity primary key,
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  called_at     timestamptz not null default now(),
  dimensions    text not null,                                         -- e.g. 'URL+Device'
  status        text not null check (status in ('ok', 'token_refused', 'daily_limit', 'server_error',
                                                'connection_failed', 'error', 'save_failed'))
);
create index if not exists cro_clarity_call_recent on flowmerce.cro_clarity_call (store_id, called_at);
comment on table flowmerce.cro_clarity_call is
  'Flowmerce CRO: every call to Microsoft Clarity, so the daily read stays under Clarity''s 10 calls a day.';

alter table flowmerce.cro_behaviour_daily enable row level security;
alter table flowmerce.cro_clarity_call enable row level security;
revoke all on flowmerce.cro_behaviour_daily, flowmerce.cro_clarity_call from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_behaviour_daily, flowmerce.cro_clarity_call to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('cro_behaviour_daily', 'cro_clarity_call')
group by table_name;
