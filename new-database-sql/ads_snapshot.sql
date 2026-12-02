-- =====================================================================================
-- Flowmerce · new database · Ads Diagnosis phase 3: a 7-day delivery snapshot from Meta
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table, flowmerce.ads_snapshot. Once a day the Ads sync reads, for the 7 days ending 3 days ago:
--   * per ad, per ad set and for the whole account: impressions, reach, frequency, spend, link clicks,
--     3-second video views and ThruPlays (reach and frequency cannot be added up from days, so they are
--     read for the 7 days as a whole);
--   * per ad: Meta's quality, engagement-rate and conversion-rate rankings;
--   * per active ad set: Meta's learning status (LEARNING, SUCCESS, FAIL = "learning limited").
-- The Diagnosis page (Ads → Diagnosis) uses them for audience saturation, learning-limited ad sets,
-- video hold rate and creative fatigue (docs/plans/ads-root-cause.md, phase 3). Until this file is run the
-- page works as before and says these checks are waiting for it.
-- About 350 rows a day per brand; rows older than 120 days are removed by the sync.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-02. Undo: ads_snapshot_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_snapshot (
  workspace_id        uuid not null references flowmerce.workspace (id),
  store_id            uuid not null references flowmerce.store (id),
  ad_account_id       uuid not null references flowmerce.ads_account (id) on delete cascade,
  level               text not null check (level in ('account', 'ad_set', 'ad')),
  external_id         text not null check (length(external_id) between 1 and 100),  -- Meta's id
  window_from         date not null,                                                 -- the ad account's own days
  window_to           date not null,
  impressions         bigint not null default 0,
  reach               bigint not null default 0,
  frequency           numeric(10,4),
  spend               numeric(14,4) not null default 0,                              -- account currency
  link_clicks         bigint not null default 0,
  video_3s            bigint not null default 0,
  thruplays           bigint not null default 0,
  quality_ranking     text,
  engagement_ranking  text,
  conversion_ranking  text,
  learning_status     text,                                                           -- ad sets only
  pulled_at           timestamptz not null default now(),
  primary key (ad_account_id, level, external_id, window_to),
  check (window_from <= window_to)
);
create index if not exists ads_snapshot_window on flowmerce.ads_snapshot (ad_account_id, window_to);
comment on table flowmerce.ads_snapshot is
  'Flowmerce Ads Diagnosis: 7-day reach, frequency, ThruPlays, Meta rankings and ad set learning status, read once a day.';

alter table flowmerce.ads_snapshot enable row level security;
revoke all on flowmerce.ads_snapshot from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_snapshot to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_snapshot'
group by table_name;
