-- =====================================================================================
-- Flowmerce · new database · Creative › Google: the lines, pictures and videos of the Google ads
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table, flowmerce.ads_google_line. Once a day the Ads job reads from Google Ads, for the last 90 full days
-- and only for ads that are on: every headline, description, picture and video with its views, clicks and cost, and for
-- Performance Max its purchases. That is four requests to Google a day per brand; Google charges nothing for them.
-- One view shows several lines at once, so these figures overlap: they compare lines and are never added up. That is
-- why they are kept apart from ads_google_item_daily and from Meta's rows.
-- About 200 to 400 rows a brand; only the newest read is kept.
-- Creative › Google shows them while CREATIVE_GOOGLE is on; ADS_GOOGLE_ASSETS switches the reading on.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-31. Undo: ads_google_assets_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_google_line (
  workspace_id   uuid not null references flowmerce.workspace (id),
  store_id       uuid not null references flowmerce.store (id),
  ad_account_id  uuid not null references flowmerce.ads_account (id) on delete cascade,
  window_from    date not null,                                              -- the ad account's own days
  window_to      date not null,
  campaign_id    text not null check (length(campaign_id) between 1 and 100),   -- Google's id
  campaign_name  text not null default '',
  channel        text not null default '',                                   -- pmax, search, display, ...
  group_id       text not null check (length(group_id) between 1 and 100),   -- the asset group, or the ad
  group_name     text not null default '',
  strength       text not null default '',                                   -- Google's own rating of the group or ad
  slot           text not null check (length(slot) between 1 and 60),        -- HEADLINE, DESCRIPTION, YOUTUBE_VIDEO, ...
  asset_id       text not null check (length(asset_id) between 1 and 100),
  words          text not null default '' check (length(words) <= 1000),     -- the line, or a picture's size
  link           text check (link is null or (link like 'https://%' and length(link) <= 2000)),   -- picture or video
  by_google      boolean not null default false,                             -- Google added it to the ad by itself
  spend          numeric(14,4) not null default 0,                           -- account currency
  impressions    bigint not null default 0,
  clicks         bigint not null default 0,
  purchases      numeric(12,2),                                              -- null: Google does not say (search ads)
  purchase_value numeric(14,2),                                              -- account currency
  pulled_at      timestamptz not null default now(),
  primary key (ad_account_id, window_to, campaign_id, group_id, slot, asset_id),
  check (window_from <= window_to)
);
comment on table flowmerce.ads_google_line is
  'Flowmerce Creative › Google: 90-day figures of every headline, description, picture and video of the Google ads that are on, read once a day.';

alter table flowmerce.ads_google_line enable row level security;
revoke all on flowmerce.ads_google_line from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_google_line to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_google_line'
group by table_name;
