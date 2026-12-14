-- =====================================================================================
-- Flowmerce · new database · Ads › Audiences: who buys, from Meta, per campaign
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table, flowmerce.ads_audience. Once a day the Ads sync reads, for the 30 days ending 3 days ago and
-- for every campaign that spent:
--   * spend, impressions, link clicks, purchases and purchase value by age and gender;
--   * the same by platform, placement and device (for example Instagram · feed · iPhone).
-- That is two Meta requests a day per brand. Meta reports purchases for these splits (as its own estimates),
-- but not by state or city: the page takes states from Shopify's sales report instead, so no order or
-- customer detail is stored here.
-- The Ads › Audiences page (team feedback, 12 Dec 2026, point 5) shows them per product line, with flags for
-- the segments that spend without selling. Until this file is run the page says the figures are waiting.
-- About 1,200 rows a day per brand; the sync keeps only the last 14 days of reads.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-12. Undo: ads_audience_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_audience (
  workspace_id        uuid not null references flowmerce.workspace (id),
  store_id            uuid not null references flowmerce.store (id),
  ad_account_id       uuid not null references flowmerce.ads_account (id) on delete cascade,
  window_from         date not null,                                                 -- the ad account's own days
  window_to           date not null,
  campaign_id         text not null check (length(campaign_id) between 1 and 100),   -- Meta's id
  campaign_name       text not null default '',
  split               text not null check (split in ('age_gender', 'placement')),
  segment             text not null check (length(segment) between 1 and 200),       -- '65+|female', 'instagram|feed|iphone'
  spend               numeric(14,4) not null default 0,                              -- account currency
  impressions         bigint not null default 0,
  link_clicks         bigint not null default 0,
  purchases           numeric(12,2) not null default 0,                              -- Meta's estimate
  purchase_value      numeric(14,4) not null default 0,                              -- account currency
  pulled_at           timestamptz not null default now(),
  primary key (ad_account_id, window_to, campaign_id, split, segment),
  check (window_from <= window_to)
);
create index if not exists ads_audience_window on flowmerce.ads_audience (ad_account_id, window_to);
comment on table flowmerce.ads_audience is
  'Flowmerce Ads › Audiences: 30-day spend and purchases per campaign by age and gender, and by platform, placement and device, read once a day.';

alter table flowmerce.ads_audience enable row level security;
revoke all on flowmerce.ads_audience from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_audience to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_audience'
group by table_name;
