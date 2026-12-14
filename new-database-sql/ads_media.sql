-- =====================================================================================
-- Flowmerce · new database · Ads › Checks: the pictures and videos each ad uses, and their shape
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table, flowmerce.ads_ad_media. For every live ad, and every ad built but not yet spending, the Ads
-- sync reads once which images and videos it uses and their width and height (Meta's image library and the ad
-- account's video library). Ads › Checks (team feedback, 12 Dec 2026, point 7) uses it to flag an ad with no
-- vertical (9:16) version for Stories and Reels. (Its other point-7 checks need no new table.)
-- An ad Meta shows from an existing post has no pictures of its own here: one row with kind 'none'.
-- Only new ads are read after the first day: a few Meta requests a day per brand. A few hundred rows per brand.
-- Until this file is run, Ads › Checks says the vertical-version check is waiting; its other checks work.
-- Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-12. Undo: ads_media_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ads_ad_media (
  workspace_id        uuid not null references flowmerce.workspace (id),
  store_id            uuid not null references flowmerce.store (id),
  ad_account_id       uuid not null references flowmerce.ads_account (id) on delete cascade,
  ad_id               text not null check (length(ad_id) between 1 and 100),          -- Meta's ad id
  media_key           text not null default '' check (length(media_key) <= 200),     -- image hash or video id; '' for none
  kind                text not null check (kind in ('image', 'video', 'none')),
  width               integer check (width is null or width > 0),                    -- pixels; null when Meta gave none
  height              integer check (height is null or height > 0),
  read_at             timestamptz not null default now(),
  primary key (ad_account_id, ad_id, media_key)
);
comment on table flowmerce.ads_ad_media is
  'Flowmerce Ads › Checks: the images and videos each Meta ad uses, with width and height, read once per ad.';

alter table flowmerce.ads_ad_media enable row level security;
revoke all on flowmerce.ads_ad_media from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_ad_media to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_ad_media'
group by table_name;
