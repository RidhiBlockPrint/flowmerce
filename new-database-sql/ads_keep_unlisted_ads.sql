-- =====================================================================================
-- Flowmerce · new database · keep the daily figures of archived and deleted Meta ads
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why: Meta's lists of campaigns, ad sets and ads leave out archived and deleted ones, but their
-- days still have spend. ads_replace_daily saved a day per ad only for ads it already knew, so those
-- days were dropped without a word. Checked 30 Nov 2026 (MIGRATION_PLAN.md, gap 1): Ridhi's ad-level
-- spend for 1–26 Nov was 10.9% below the account total (₹6.03M vs ₹6.77M); CPC 0.15%. The account
-- totals were right. The old database kept every ad's days, so this is a gap of the new one.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. ads_replace_daily (same name, same arguments, same answer: the ad rows written):
--      a. before saving, makes a placeholder for each campaign, ad set and ad that the figures name
--         but the database does not have yet, from Meta's own ids and names in the figures (Flowmerce
--         sends them from 30 Nov 2026 on). Placeholders get status ARCHIVED (Meta's lists leave out
--         archived and deleted ones, and the figures do not say which). It never changes a row that is
--         already there; when Meta lists the ad again, the normal save fills in the rest;
--      b. saves the days as before;
--      c. anything it still could not keep per ad (figures without ad set or campaign) is added to
--         rows_failed on the Meta account's running run in sync_run, so a gap is never silent.
--   2. Marks every ad account (both Meta, and Google) as "not loaded yet", so the next Ads round
--      reloads it from the start: 90 days, or from ADS_LOAD_FROM (1 Jun 2026) when that is set.
--      This does not call Meta or Google now; that happens on the next Ads round.
--      (Changed 1 Dec 2026: Flowmerce fills the Ads tables itself on this database, from 1 Jun 2026.)
-- Changes no other rows. The last statement shows what is there.
-- Written 2026-11-30. Undo: ads_keep_unlisted_ads_rollback.sql
-- =====================================================================================

begin;

-- ================================================================ 1. ads_replace_daily
create or replace function flowmerce.ads_replace_daily(p_account uuid, p_from date, p_to date, p_rows jsonb)
returns integer
language plpgsql security invoker set search_path = '' as $$
declare
  a flowmerce.ads_account;
  n integer;
  wanted integer;
begin
  select * into a from flowmerce.ads_account where id = p_account;
  if a.id is null then
    raise exception 'unknown ad account %', p_account using errcode = '22023';
  end if;

  -- a. placeholders, parents first. "on conflict do nothing": a row already there is never changed.
  insert into flowmerce.ads_campaign (workspace_id, store_id, ad_account_id, platform, external_id, name, status)
  select a.workspace_id, a.store_id, a.id, a.platform, x.campaign_id, coalesce(x.campaign_name, ''), 'ARCHIVED'
  from (select distinct on (y.campaign_id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(campaign_id text, campaign_name text, day date)
        where coalesce(y.campaign_id, '') <> '' and y.day between p_from and p_to
        order by y.campaign_id, y.day desc) x
  where not exists (select 1 from flowmerce.ads_campaign c
                    where c.platform = a.platform and c.external_id = x.campaign_id)
  on conflict (platform, external_id) do nothing;

  insert into flowmerce.ads_group (workspace_id, store_id, campaign_id, platform, kind, external_id, name, status)
  select a.workspace_id, a.store_id, c.id, a.platform,
         case when a.platform = 'meta' then 'ad_set' else 'ad_group' end,
         x.ad_set_id, coalesce(x.ad_set_name, ''), 'ARCHIVED'
  from (select distinct on (y.ad_set_id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
          ad_set_id text, ad_set_name text, campaign_id text, day date)
        where coalesce(y.ad_set_id, '') <> '' and y.day between p_from and p_to
        order by y.ad_set_id, y.day desc) x
  join flowmerce.ads_campaign c on c.ad_account_id = a.id and c.platform = a.platform
                               and c.external_id = x.campaign_id
  where not exists (select 1 from flowmerce.ads_group g
                    where g.platform = a.platform and g.external_id = x.ad_set_id)
  on conflict (platform, external_id) do nothing;

  insert into flowmerce.ads_ad (workspace_id, store_id, ad_group_id, platform, external_id, name, status)
  select a.workspace_id, a.store_id, g.id, a.platform, x.ad_id, coalesce(x.ad_name, ''), 'ARCHIVED'
  from (select distinct on (y.ad_id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(ad_id text, ad_name text, ad_set_id text, day date)
        where coalesce(y.ad_id, '') <> '' and y.day between p_from and p_to
        order by y.ad_id, y.day desc) x
  join flowmerce.ads_group g on g.platform = a.platform and g.external_id = x.ad_set_id
  join flowmerce.ads_campaign c on c.id = g.campaign_id and c.ad_account_id = a.id
  where not exists (select 1 from flowmerce.ads_ad ad
                    where ad.platform = a.platform and ad.external_id = x.ad_id)
  on conflict (platform, external_id) do nothing;

  -- b. the days, as before
  delete from flowmerce.ads_daily d
   where d.store_id = a.store_id and d.platform = a.platform and d.day between p_from and p_to
     and ((d.level = 'account' and d.entity_id = a.id)
          or (d.level = 'ad' and d.entity_id in (select ad.id
                                                 from flowmerce.ads_ad ad
                                                 join flowmerce.ads_group g on g.id = ad.ad_group_id
                                                 join flowmerce.ads_campaign c on c.id = g.campaign_id
                                                 where c.ad_account_id = a.id)));

  insert into flowmerce.ads_daily (workspace_id, store_id, day, level, entity_id, platform, currency, spend, impressions,
                                   clicks, outbound_clicks, link_clicks, landing_page_views, add_to_cart,
                                   initiate_checkout, purchases, purchase_value, video_3s_views, video_p25, video_p50,
                                   video_p75, video_p95, video_plays, video_watch_seconds)
  select a.workspace_id, a.store_id, x.day, 'ad', ad.id, a.platform, a.currency, coalesce(x.spend, 0),
         coalesce(x.impressions, 0), coalesce(x.clicks, 0), coalesce(x.clicks, 0), coalesce(x.link_clicks, 0),
         coalesce(x.lpv, 0), coalesce(x.atc, 0), coalesce(x.ic, 0), coalesce(x.purchases, 0), coalesce(x.value, 0),
         coalesce(x.v3, 0), coalesce(x.p25, 0), coalesce(x.p50, 0), coalesce(x.p75, 0), coalesce(x.p95, 0),
         coalesce(x.plays, 0), coalesce(x.watch_s, 0)
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(
    ad_id text, day date, spend numeric, impressions bigint, clicks bigint, link_clicks bigint, lpv bigint, atc bigint,
    ic bigint, purchases numeric, value numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
    plays bigint, watch_s numeric)
  join (select ad.id, ad.external_id
        from flowmerce.ads_ad ad
        join flowmerce.ads_group g on g.id = ad.ad_group_id
        join flowmerce.ads_campaign c on c.id = g.campaign_id
        where c.ad_account_id = a.id) ad on ad.external_id = x.ad_id
  where x.day between p_from and p_to;
  get diagnostics n = row_count;

  insert into flowmerce.ads_daily (workspace_id, store_id, day, level, entity_id, platform, currency, spend, impressions,
                                   clicks, outbound_clicks, link_clicks, landing_page_views, add_to_cart,
                                   initiate_checkout, purchases, purchase_value, video_3s_views, video_p25, video_p50,
                                   video_p75, video_p95, video_plays, video_watch_seconds)
  select a.workspace_id, a.store_id, x.day, 'account', a.id, a.platform, a.currency, sum(coalesce(x.spend, 0)),
         sum(coalesce(x.impressions, 0)), sum(coalesce(x.clicks, 0)), sum(coalesce(x.clicks, 0)),
         sum(coalesce(x.link_clicks, 0)), sum(coalesce(x.lpv, 0)), sum(coalesce(x.atc, 0)), sum(coalesce(x.ic, 0)),
         sum(coalesce(x.purchases, 0)), sum(coalesce(x.value, 0)), sum(coalesce(x.v3, 0)), sum(coalesce(x.p25, 0)),
         sum(coalesce(x.p50, 0)), sum(coalesce(x.p75, 0)), sum(coalesce(x.p95, 0)), sum(coalesce(x.plays, 0)),
         sum(coalesce(x.watch_s, 0))
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(
    ad_id text, day date, spend numeric, impressions bigint, clicks bigint, link_clicks bigint, lpv bigint, atc bigint,
    ic bigint, purchases numeric, value numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
    plays bigint, watch_s numeric)
  where x.day between p_from and p_to
  group by x.day;

  -- c. what could still not be kept per ad goes on the run log (the running Meta run of this store)
  select count(*) into wanted
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(ad_id text, day date)
  where coalesce(x.ad_id, '') <> '' and x.day between p_from and p_to;
  if wanted > n then
    update flowmerce.sync_run r set rows_failed = coalesce(r.rows_failed, 0) + (wanted - n)
    where r.id = (select y.id from flowmerce.sync_run y
                  where y.store_id = a.store_id and y.source = a.platform || '_ads' and y.stream = 'ads.daily'
                    and y.status = 'running'
                  order by y.started_at desc limit 1);
  end if;
  return n;
end $$;

-- create or replace keeps the existing rights; set them again anyway, as ads_functions.sql does
revoke all on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) from public, anon, authenticated;
grant execute on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) to service_role;

-- ================================================================ 2. re-read 90 days on the next round
update flowmerce.ads_account set first_day = null where first_day is not null;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'function'::text as what, p.proname::text as detail
from pg_proc p
where p.pronamespace = 'flowmerce'::regnamespace and p.proname = 'ads_replace_daily'
  and pg_get_functiondef(p.oid) like '%placeholders, parents first%'
union all
select 'Ad account to reload on the next round', s.code || ' ' || a.platform || ' ' || a.name
from flowmerce.ads_account a join flowmerce.store s on s.id = a.store_id
where a.first_day is null
order by 1, 2;
