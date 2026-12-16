-- =====================================================================================
-- Flowmerce · new database · Creative Strategist: who made each ad ("Made by")
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 14 Dec 2026: editors and designers see the figures of the ads they made (Creative > My creatives).
-- Exactly one maker per ad, picked from the people in Settings → Team (flowmerce.auth), never a typed name.
--
-- Adds, and changes no existing row:
--   flowmerce.creative_ad_maker   one row per ad that has a maker (ad_id = ads_ad.external_id, as creative_ad_tag).
--                                 No row = "not set". A person removed from flowmerce.auth takes their rows with them
--                                 (the ads go back to "not set"); a person switched off (is_active = false) keeps them.
-- Its own table, not a column on creative_ad_tag: saving a maker must not mark Claude's tags as set by hand.
-- Security as for the other creative_* tables: row level security on, the server (service_role) only.
--
-- Written 2026-12-14. Undo: creative_makers_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.creative_ad_maker (
  ad_id         text primary key check (length(ad_id) between 1 and 100),  -- ads_ad.external_id
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  made_by       uuid not null references flowmerce.auth (id) on delete cascade,
  updated_by    text not null default '' check (length(updated_by) <= 200),
  updated_at    timestamptz not null default now()
);
create index if not exists creative_ad_maker_store on flowmerce.creative_ad_maker (store_id);
create index if not exists creative_ad_maker_made_by on flowmerce.creative_ad_maker (made_by);
comment on table flowmerce.creative_ad_maker is
  'Flowmerce Creative Strategist: the team member who made each ad (one per ad), for Creative > My creatives.';

drop trigger if exists creative_ad_maker_updated_at on flowmerce.creative_ad_maker;
create trigger creative_ad_maker_updated_at before update on flowmerce.creative_ad_maker
  for each row execute function flowmerce.creative_touch_updated_at();

alter table flowmerce.creative_ad_maker enable row level security;
revoke all on flowmerce.creative_ad_maker from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.creative_ad_maker to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select count(*) as "ads with a maker" from flowmerce.creative_ad_maker;
