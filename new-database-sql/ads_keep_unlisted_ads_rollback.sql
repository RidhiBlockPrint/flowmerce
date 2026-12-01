-- =====================================================================================
-- Flowmerce · new database · UNDO ads_keep_unlisted_ads.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts ads_replace_daily back as ads_functions.sql made it (days of ads the database does not know
-- are dropped again, without a word), and gives each Meta ad account back its oldest loaded day
-- (the oldest day it has figures for), so the next Ads round does not re-read 90 days.
-- NOT removed: placeholder campaigns, ad sets and ads (status ARCHIVED) and the days saved for them.
-- They are Meta's real figures; the old function just could not make them.
-- =====================================================================================

begin;

create or replace function flowmerce.ads_replace_daily(p_account uuid, p_from date, p_to date, p_rows jsonb)
returns integer
language plpgsql security invoker set search_path = '' as $$
declare
  a flowmerce.ads_account;
  n integer;
begin
  select * into a from flowmerce.ads_account where id = p_account;
  if a.id is null then
    raise exception 'unknown ad account %', p_account using errcode = '22023';
  end if;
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
  return n;
end $$;

revoke all on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) from public, anon, authenticated;
grant execute on function flowmerce.ads_replace_daily(uuid, date, date, jsonb) to service_role;

update flowmerce.ads_account a
   set first_day = (select min(d.day) from flowmerce.ads_daily d where d.level = 'account' and d.entity_id = a.id)
 where a.platform = 'meta' and a.first_day is null;

notify pgrst, 'reload schema';

commit;

select s.code as store, a.name as meta_account, a.first_day as oldest_day_loaded,
       pg_get_functiondef('flowmerce.ads_replace_daily(uuid,date,date,jsonb)'::regprocedure)
         like '%placeholders, parents first%' as placeholders_still_made
from flowmerce.ads_account a join flowmerce.store s on s.id = a.store_id
where a.platform = 'meta'
order by 1;
