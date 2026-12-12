-- =====================================================================================
-- Flowmerce · new database · UNDO of ads_thruplays.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Puts back ads_replace_daily as ads_keep_unlisted_ads.sql left it and ads_ad_windows as
-- ads_functions.sql left it, then removes the column ads_daily.video_thruplays (the ThruPlays saved
-- since are lost; every other figure stays). Run it only after Flowmerce no longer reads the new
-- columns, or with the Flowmerce of before 10 Dec 2026: Flowmerce shows "—" for hold rate either way.
-- Written 2026-12-10.
-- =====================================================================================

begin;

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

drop function if exists flowmerce.ads_ad_windows(uuid, date, date, date, date);
-- Per ad totals in US dollars for the windows cur, prev, d3, d7 and d14 (ad_id: Meta's ad id).
create function flowmerce.ads_ad_windows(p_account uuid, p_from date, p_to date, p_prev_from date,
                                                    p_prev_to date)
returns table (ad_id text, w text, spend numeric, value numeric, impressions bigint, clicks bigint, lpv bigint,
               atc bigint, ic bigint, purchases numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
               plays bigint, watch_s numeric)
language sql stable security invoker set search_path = '' as $$
  with acc as (select a.id, a.workspace_id, a.currency from flowmerce.ads_account a where a.id = p_account),
  win(wname, f, t) as (values ('cur', p_from, p_to), ('prev', p_prev_from, p_prev_to), ('d3', p_to - 2, p_to),
                              ('d7', p_to - 6, p_to), ('d14', p_to - 13, p_to)),
  mine as (
    select ad.id, ad.external_id
    from flowmerce.ads_ad ad
    join flowmerce.ads_group g on g.id = ad.ad_group_id
    join flowmerce.ads_campaign c on c.id = g.campaign_id
    where c.ad_account_id = p_account
  ),
  src as (
    select m.external_id as ad_ext, d.day as dday, d.spend as sp, coalesce(d.purchase_value, 0) as val,
           d.impressions as imp, d.clicks as clk, coalesce(d.landing_page_views, 0) as lpv_n,
           coalesce(d.add_to_cart, 0) as atc_n, coalesce(d.initiate_checkout, 0) as ic_n,
           coalesce(d.purchases, 0) as pur, coalesce(d.video_3s_views, 0) as v3_n, coalesce(d.video_p25, 0) as p25_n,
           coalesce(d.video_p50, 0) as p50_n, coalesce(d.video_p75, 0) as p75_n, d.video_p95 as p95_n,
           d.video_plays as plays_n, d.video_watch_seconds as watch_n,
           flowmerce.ads_rate_on(acc.workspace_id, acc.currency, d.day) as r
    from flowmerce.ads_daily d
    join mine m on m.id = d.entity_id
    cross join acc
    where d.level = 'ad' and d.day between least(p_from, p_prev_from, p_to - 13) and p_to
  )
  select x.ad_ext, win.wname, round(sum(x.sp / x.r), 2), round(sum(x.val / x.r), 2), sum(x.imp)::bigint,
         sum(x.clk)::bigint, sum(x.lpv_n)::bigint, sum(x.atc_n)::bigint, sum(x.ic_n)::bigint, sum(x.pur),
         sum(x.v3_n)::bigint, sum(x.p25_n)::bigint, sum(x.p50_n)::bigint, sum(x.p75_n)::bigint, sum(x.p95_n)::bigint,
         sum(x.plays_n)::bigint, sum(x.watch_n)
  from win
  join src x on x.dday between win.f and win.t
  group by x.ad_ext, win.wname
$$;


revoke all on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) from public, anon, authenticated;
grant execute on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) to service_role;
revoke all on function flowmerce.ads_ad_windows(uuid, date, date, date, date) from public, anon, authenticated;
grant execute on function flowmerce.ads_ad_windows(uuid, date, date, date, date) to service_role;

alter table flowmerce.ads_daily drop column if exists video_thruplays;

notify pgrst, 'reload schema';

commit;

select 'column still there (should be no rows)'::text as what, column_name::text as detail
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_daily' and column_name = 'video_thruplays';
