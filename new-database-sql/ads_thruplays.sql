-- =====================================================================================
-- Flowmerce · new database · ThruPlays per ad per day, and link clicks and ThruPlays per ad
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 10 Dec 2026): the media buyer's sheet judges a video by its hold rate, ThruPlays ÷
-- impressions. Flowmerce read every video figure per ad per day except ThruPlays, so the work-list
-- pages could not show it. The funnel of one ad set or one creative also needs link clicks per ad,
-- which the per-ad totals did not return (they returned outbound clicks only).
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. NEW column ads_daily.video_thruplays (empty = not read for that day). Days saved before this
--      stay empty: Flowmerce shows "—" for their hold rate, never a guess.
--   2. ads_replace_daily (same name, same arguments, same answer) also saves ThruPlays. Flowmerce
--      sends them from 10 Dec 2026 on; an older Flowmerce that does not send them leaves the column
--      empty, so the order of running this file and deploying does not matter.
--   3. ads_ad_windows returns three more columns: link_clicks, thruplays (the sum over the days
--      that have them) and tp_impressions (the impressions of those same days, the hold rate's
--      base). It is dropped and made again because its answer changes; Flowmerce reads the new
--      columns only when they are there.
-- Changes no existing rows. The last statement shows what is there.
-- Written 2026-12-10. Undo: ads_thruplays_rollback.sql
-- =====================================================================================

begin;

-- ================================================================ 1. the column
alter table flowmerce.ads_daily add column if not exists video_thruplays bigint;
comment on column flowmerce.ads_daily.video_thruplays is
  'Flowmerce Ads: ThruPlays (watched 15 seconds or to the end). Empty = not read for that day (before 10 Dec 2026).';

-- ================================================================ 2. ads_replace_daily saves ThruPlays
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

  -- b. the days, as before, now with ThruPlays (null when the figures do not carry them)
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
                                   video_p75, video_p95, video_plays, video_watch_seconds, video_thruplays)
  select a.workspace_id, a.store_id, x.day, 'ad', ad.id, a.platform, a.currency, coalesce(x.spend, 0),
         coalesce(x.impressions, 0), coalesce(x.clicks, 0), coalesce(x.clicks, 0), coalesce(x.link_clicks, 0),
         coalesce(x.lpv, 0), coalesce(x.atc, 0), coalesce(x.ic, 0), coalesce(x.purchases, 0), coalesce(x.value, 0),
         coalesce(x.v3, 0), coalesce(x.p25, 0), coalesce(x.p50, 0), coalesce(x.p75, 0), coalesce(x.p95, 0),
         coalesce(x.plays, 0), coalesce(x.watch_s, 0), x.thruplays
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(
    ad_id text, day date, spend numeric, impressions bigint, clicks bigint, link_clicks bigint, lpv bigint, atc bigint,
    ic bigint, purchases numeric, value numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
    plays bigint, watch_s numeric, thruplays bigint)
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
                                   video_p75, video_p95, video_plays, video_watch_seconds, video_thruplays)
  select a.workspace_id, a.store_id, x.day, 'account', a.id, a.platform, a.currency, sum(coalesce(x.spend, 0)),
         sum(coalesce(x.impressions, 0)), sum(coalesce(x.clicks, 0)), sum(coalesce(x.clicks, 0)),
         sum(coalesce(x.link_clicks, 0)), sum(coalesce(x.lpv, 0)), sum(coalesce(x.atc, 0)), sum(coalesce(x.ic, 0)),
         sum(coalesce(x.purchases, 0)), sum(coalesce(x.value, 0)), sum(coalesce(x.v3, 0)), sum(coalesce(x.p25, 0)),
         sum(coalesce(x.p50, 0)), sum(coalesce(x.p75, 0)), sum(coalesce(x.p95, 0)), sum(coalesce(x.plays, 0)),
         sum(coalesce(x.watch_s, 0)), sum(x.thruplays)
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(
    ad_id text, day date, spend numeric, impressions bigint, clicks bigint, link_clicks bigint, lpv bigint, atc bigint,
    ic bigint, purchases numeric, value numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
    plays bigint, watch_s numeric, thruplays bigint)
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


-- ================================================================ 3. ads_ad_windows with link clicks and ThruPlays
drop function if exists flowmerce.ads_ad_windows(uuid, date, date, date, date);
create function flowmerce.ads_ad_windows(p_account uuid, p_from date, p_to date, p_prev_from date,
                                         p_prev_to date)
returns table (ad_id text, w text, spend numeric, value numeric, impressions bigint, clicks bigint, lpv bigint,
               atc bigint, ic bigint, purchases numeric, v3 bigint, p25 bigint, p50 bigint, p75 bigint, p95 bigint,
               plays bigint, watch_s numeric, link_clicks bigint, thruplays bigint, tp_impressions bigint)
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
           d.video_plays as plays_n, d.video_watch_seconds as watch_n, coalesce(d.link_clicks, 0) as link_n,
           d.video_thruplays as tp_n,
           flowmerce.ads_rate_on(acc.workspace_id, acc.currency, d.day) as r
    from flowmerce.ads_daily d
    join mine m on m.id = d.entity_id
    cross join acc
    where d.level = 'ad' and d.day between least(p_from, p_prev_from, p_to - 13) and p_to
  )
  select x.ad_ext, win.wname, round(sum(x.sp / x.r), 2), round(sum(x.val / x.r), 2), sum(x.imp)::bigint,
         sum(x.clk)::bigint, sum(x.lpv_n)::bigint, sum(x.atc_n)::bigint, sum(x.ic_n)::bigint, sum(x.pur),
         sum(x.v3_n)::bigint, sum(x.p25_n)::bigint, sum(x.p50_n)::bigint, sum(x.p75_n)::bigint, sum(x.p95_n)::bigint,
         sum(x.plays_n)::bigint, sum(x.watch_n), sum(x.link_n)::bigint, sum(x.tp_n)::bigint,
         (sum(x.imp) filter (where x.tp_n is not null))::bigint
  from win
  join src x on x.dday between win.f and win.t
  group by x.ad_ext, win.wname
$$;

-- rights as ads_functions.sql sets them
revoke all on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) from public, anon, authenticated;
grant execute on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) to service_role;
revoke all on function flowmerce.ads_ad_windows(uuid, date, date, date, date) from public, anon, authenticated;
grant execute on function flowmerce.ads_ad_windows(uuid, date, date, date, date) to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'column'::text as what, column_name::text as detail
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'ads_daily' and column_name = 'video_thruplays'
union all
select 'function', p.proname::text
from pg_proc p
where p.pronamespace = 'flowmerce'::regnamespace
  and ((p.proname = 'ads_replace_daily' and pg_get_functiondef(p.oid) like '%video_thruplays%')
       or (p.proname = 'ads_ad_windows' and pg_get_functiondef(p.oid) like '%tp_impressions%'))
order by 1, 2;
