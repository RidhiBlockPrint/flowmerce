-- =====================================================================================
-- Flowmerce · new database · what the Ads page needs to save and add up its figures
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why: the Ads page copies Meta and Google Ads figures into the database and adds them up there
-- (a week of figures is thousands of rows; adding them up in the database keeps the app small). The
-- old database had functions for this in schema `ads`. The new database has the tables
-- (ads_account, ads_campaign, ads_group, ads_ad, ads_creative, ads_daily) but no such functions,
-- and no place for Google's daily figures per keyword and per product.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. NEW table ads_google_item_daily: Google Ads figures per campaign, ad group, search term,
--      keyword and product per day (the same as the old ads.g_daily).
--   2. The starting rupee rate (88 rupees for one US dollar, from 2000-01-01), as the old database
--      had, only when no USD -> INR rate is there yet. The team's own later rates are set on the
--      Ads page (Rules) and must be copied from the old database.
--   3. Functions Flowmerce calls (all take the ad account's id from ads_account):
--        saving:  ads_begin_sync, ads_end_sync, ads_save_campaigns, ads_save_groups, ads_save_ads,
--                 ads_save_lifetime, ads_replace_daily, ads_g_replace
--        totals:  ads_rate_on, ads_account_days, ads_ad_windows, ads_store_days, ads_g_days, ads_g_sum
--      Meta figures go to ads_daily per ad (level 'ad') plus one total per day (level 'account');
--      Google figures go to ads_google_item_daily, and their campaign and account totals to
--      ads_daily too, so the new design's own views (ads_vs_store_daily) see both.
--      A sync is logged in sync_run (source meta_ads / google_ads, stream ads.daily); the running
--      row is the lock that stops two syncs of one account at once.
-- Changes no existing rows. The last statement lists what is there.
-- Written 2026-11-27 (Ads move to the new database). Undo: ads_functions_rollback.sql
-- =====================================================================================

begin;

-- ================================================================ 1. Google figures per item and day
create table if not exists flowmerce.ads_google_item_daily (
  workspace_id          uuid not null references flowmerce.workspace (id),
  store_id              uuid not null references flowmerce.store (id),
  ad_account_id         uuid not null references flowmerce.ads_account (id) on delete cascade,
  kind                  text not null check (kind in ('campaign', 'group', 'term', 'keyword', 'product')),
  item                  text not null check (length(item) between 1 and 400),  -- Google's id, or the search term
  campaign_external_id  text not null default '',
  day                   date not null,                                          -- the ad account's own day
  label                 text not null default '',
  extra                 text not null default '',
  spend                 numeric(14,4) not null default 0,                       -- account currency
  impressions           bigint not null default 0,
  clicks                bigint not null default 0,
  purchases             numeric(12,2) not null default 0,
  value                 numeric(14,2) not null default 0,                       -- purchase value, account currency
  pulled_at             timestamptz not null default now(),
  primary key (ad_account_id, kind, item, campaign_external_id, day)
);
create index if not exists ads_google_item_daily_span on flowmerce.ads_google_item_daily (ad_account_id, kind, day);
comment on table flowmerce.ads_google_item_daily is
  'Flowmerce Ads (Google): figures per campaign, ad group, search term, keyword and product per account day, account currency.';

alter table flowmerce.ads_google_item_daily enable row level security;
revoke all on flowmerce.ads_google_item_daily from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ads_google_item_daily to service_role;

-- ================================================================ 2. starting rupee rate
insert into flowmerce.fx_rate (workspace_id, from_currency, to_currency, valid_from, rate, note)
select w.id, 'USD', 'INR', date '2000-01-01', 88, 'Starting rate (Daily sheet, 24 Oct 2026), as in the old database'
from flowmerce.workspace w
where not exists (select 1 from flowmerce.fx_rate r
                  where r.workspace_id = w.id and r.from_currency = 'USD' and r.to_currency = 'INR');

-- ================================================================ 3. functions
-- Units of p_currency for one US dollar on a day (1 for USD; empty when no rate is set).
create or replace function flowmerce.ads_rate_on(p_workspace uuid, p_currency text, p_day date)
returns numeric
language sql stable security invoker set search_path = '' as $$
  select case when p_currency = 'USD' then 1::numeric
              else (select r.rate from flowmerce.fx_rate r
                    where r.workspace_id = p_workspace and r.from_currency = 'USD' and r.to_currency = p_currency
                      and r.valid_from <= p_day
                    order by r.valid_from desc limit 1) end
$$;

-- Take the account's sync lock: a 'running' sync_run row. No row back = another sync holds it.
create or replace function flowmerce.ads_begin_sync(p_account uuid)
returns table (got_lock boolean, full_at timestamptz, loaded_from date)
language plpgsql security invoker set search_path = '' as $$
declare
  a flowmerce.ads_account;
begin
  select * into a from flowmerce.ads_account where id = p_account;
  if a.id is null then
    return;
  end if;
  -- the check and the insert below run one process at a time per account
  perform pg_advisory_xact_lock(hashtextextended('flowmerce.ads_sync:' || p_account::text, 0));
  -- a run left 'running' for 45 minutes belongs to a process that stopped
  update flowmerce.sync_run r
     set status = 'failed', finished_at = now(), error = 'Interrupted: the run did not end within 45 minutes.'
   where r.store_id = a.store_id and r.source = a.platform || '_ads' and r.stream = 'ads.daily'
     and r.status = 'running' and r.started_at < now() - interval '45 minutes';
  if exists (select 1 from flowmerce.sync_run r
             where r.store_id = a.store_id and r.source = a.platform || '_ads' and r.stream = 'ads.daily'
               and r.status = 'running') then
    return;
  end if;
  insert into flowmerce.sync_run (workspace_id, store_id, source, stream, triggered_by, status)
  values (a.workspace_id, a.store_id, a.platform || '_ads', 'ads.daily', 'flowmerce', 'running');
  return query select true, a.last_full_at, a.first_day;
end $$;

-- Release the lock and record how the sync went (and, after a good full read, when; after a good
-- first load, from which day figures are loaded).
create or replace function flowmerce.ads_end_sync(p_account uuid, p_ok boolean, p_error text, p_full boolean,
                                                  p_first_day date, p_rows integer default null)
returns void
language plpgsql security invoker set search_path = '' as $$
declare
  a flowmerce.ads_account;
begin
  select * into a from flowmerce.ads_account where id = p_account;
  if a.id is null then
    return;
  end if;
  update flowmerce.sync_run r set
    status       = case when p_ok then 'ok' else 'failed' end,
    finished_at  = now(),
    error        = case when p_ok then null else left(p_error, 1000) end,
    rows_written = coalesce(p_rows, r.rows_written)
  where r.id = (select x.id from flowmerce.sync_run x
                where x.store_id = a.store_id and x.source = a.platform || '_ads' and x.stream = 'ads.daily'
                  and x.status = 'running'
                order by x.started_at desc limit 1);
  update flowmerce.ads_account set
    last_full_at = case when p_ok and p_full then now() else last_full_at end,
    first_day    = case when p_ok and p_first_day is not null
                        then least(coalesce(first_day, p_first_day), p_first_day) else first_day end,
    synced_at    = now()
  where id = p_account;
end $$;

-- Campaigns (Meta and Google), by the platform's own id. Returns the rows saved.
create or replace function flowmerce.ads_save_campaigns(p_account uuid, p_rows jsonb)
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
  insert into flowmerce.ads_campaign as t (workspace_id, store_id, ad_account_id, platform, external_id, name, objective,
                                           status, daily_budget, lifetime_budget, bid_strategy, src_created_at,
                                           budget_changed_at, channel, synced_at)
  select a.workspace_id, a.store_id, a.id, a.platform, x.id, coalesce(x.name, ''), x.objective, coalesce(x.status, ''),
         x.daily_budget, x.lifetime_budget, x.bid_strategy, x.created_time, x.budget_changed_at, x.channel,
         coalesce(x.synced_at, now())
  from (select distinct on (y.id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
          id text, name text, objective text, status text, daily_budget numeric, lifetime_budget numeric,
          bid_strategy text, created_time timestamptz, budget_changed_at timestamptz, channel text, synced_at timestamptz)
        where coalesce(y.id, '') <> ''
        order by y.id) x
  on conflict (platform, external_id) do update set
    ad_account_id     = excluded.ad_account_id,
    name              = excluded.name,
    objective         = excluded.objective,
    status            = excluded.status,
    daily_budget      = excluded.daily_budget,
    lifetime_budget   = excluded.lifetime_budget,
    bid_strategy      = excluded.bid_strategy,
    src_created_at    = coalesce(excluded.src_created_at, t.src_created_at),
    budget_changed_at = excluded.budget_changed_at,
    channel           = coalesce(excluded.channel, t.channel),
    synced_at         = excluded.synced_at;
  get diagnostics n = row_count;
  return n;
end $$;

-- Meta ad sets (ads_group kind 'ad_set'). Ad sets of a campaign not saved yet are skipped.
create or replace function flowmerce.ads_save_groups(p_account uuid, p_rows jsonb)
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
  insert into flowmerce.ads_group as t (workspace_id, store_id, campaign_id, platform, kind, external_id, name, status,
                                        daily_budget, optimization_goal, synced_at)
  select a.workspace_id, a.store_id, c.id, a.platform,
         case when a.platform = 'meta' then 'ad_set' else 'ad_group' end,
         x.id, coalesce(x.name, ''), coalesce(x.status, ''), x.daily_budget, x.optimization_goal,
         coalesce(x.synced_at, now())
  from (select distinct on (y.id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
          id text, campaign_id text, name text, status text, daily_budget numeric, optimization_goal text,
          synced_at timestamptz)
        where coalesce(y.id, '') <> ''
        order by y.id) x
  join flowmerce.ads_campaign c on c.ad_account_id = a.id and c.external_id = x.campaign_id
  on conflict (platform, external_id) do update set
    campaign_id       = excluded.campaign_id,
    name              = excluded.name,
    status            = excluded.status,
    daily_budget      = excluded.daily_budget,
    optimization_goal = excluded.optimization_goal,
    synced_at         = excluded.synced_at;
  get diagnostics n = row_count;
  return n;
end $$;

-- Meta ads and their creatives (format, video, thumbnail). A creative is Meta's creative id, or
-- 'ad:<ad id>' when Meta gave none. Ads of an ad set not saved yet are skipped.
create or replace function flowmerce.ads_save_ads(p_account uuid, p_rows jsonb)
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
  insert into flowmerce.ads_creative as t (workspace_id, store_id, ad_account_id, platform, external_id, format,
                                           video_id, thumbnail_url, synced_at)
  select a.workspace_id, a.store_id, a.id, a.platform, x.creative_key, x.format, x.video_id, x.thumbnail_url,
         coalesce(x.synced_at, now())
  from (select distinct on (k.creative_key) k.*
        from (select y.*, coalesce(nullif(y.creative_id, ''), 'ad:' || y.id) as creative_key
              from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
                id text, creative_id text, format text, video_id text, thumbnail_url text, synced_at timestamptz)
              where coalesce(y.id, '') <> '') k
        order by k.creative_key) x
  on conflict (platform, external_id) do update set
    ad_account_id = excluded.ad_account_id,
    format        = coalesce(excluded.format, t.format),
    video_id      = coalesce(excluded.video_id, t.video_id),
    thumbnail_url = coalesce(excluded.thumbnail_url, t.thumbnail_url),
    synced_at     = excluded.synced_at;

  insert into flowmerce.ads_ad as t (workspace_id, store_id, ad_group_id, creative_id, platform, external_id, name,
                                     status, src_created_at, post_id, synced_at)
  select a.workspace_id, a.store_id, g.id, cr.id, a.platform, x.id, coalesce(x.name, ''), coalesce(x.status, ''),
         x.created_time, x.post_id, coalesce(x.synced_at, now())
  from (select distinct on (y.id) y.*
        from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
          id text, ad_set_id text, creative_id text, name text, status text, created_time timestamptz, post_id text,
          synced_at timestamptz)
        where coalesce(y.id, '') <> ''
        order by y.id) x
  join flowmerce.ads_group g on g.platform = a.platform and g.external_id = x.ad_set_id
  join flowmerce.ads_campaign c on c.id = g.campaign_id and c.ad_account_id = a.id
  left join flowmerce.ads_creative cr
         on cr.platform = a.platform and cr.external_id = coalesce(nullif(x.creative_id, ''), 'ad:' || x.id)
  on conflict (platform, external_id) do update set
    ad_group_id    = excluded.ad_group_id,
    creative_id    = coalesce(excluded.creative_id, t.creative_id),
    name           = excluded.name,
    status         = excluded.status,
    src_created_at = coalesce(excluded.src_created_at, t.src_created_at),
    post_id        = excluded.post_id,
    synced_at      = excluded.synced_at;
  get diagnostics n = row_count;
  return n;
end $$;

-- Each ad's lifetime totals (account currency). Ads not saved are skipped. Returns the ads updated.
create or replace function flowmerce.ads_save_lifetime(p_account uuid, p_at timestamptz, p_rows jsonb)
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
  update flowmerce.ads_ad t
     set lt_spend = x.spend, lt_purchases = x.purchases, lt_value = x.value, lt_at = p_at
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(ad_id text, spend numeric, purchases numeric, value numeric),
       flowmerce.ads_group g, flowmerce.ads_campaign c
  where t.platform = a.platform and t.external_id = x.ad_id
    and g.id = t.ad_group_id and c.id = g.campaign_id and c.ad_account_id = a.id;
  get diagnostics n = row_count;
  return n;
end $$;

-- Replace the Meta account's daily figures for p_from..p_to in one step: one row per ad per day
-- (level 'ad'; ads not saved are left out of that level) and one total per day (level 'account',
-- every row counted). Returns the ad rows written.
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

-- Per day totals of the Meta account in US dollars, oldest first (vimp: impressions of video ads).
create or replace function flowmerce.ads_account_days(p_account uuid, p_from date, p_to date)
returns table (day date, spend numeric, value numeric, impressions bigint, vimp bigint, clicks bigint,
               link_clicks bigint, lpv bigint, atc bigint, ic bigint, purchases numeric, v3 bigint, rate numeric)
language sql stable security invoker set search_path = '' as $$
  with acc as (select a.id, a.workspace_id, a.currency from flowmerce.ads_account a where a.id = p_account),
  vid as (
    select d.day as vday, sum(d.impressions)::bigint as vimp
    from flowmerce.ads_daily d
    join flowmerce.ads_ad ad on ad.id = d.entity_id
    join flowmerce.ads_group g on g.id = ad.ad_group_id
    join flowmerce.ads_campaign c on c.id = g.campaign_id
    join flowmerce.ads_creative cr on cr.id = ad.creative_id
    where d.level = 'ad' and d.day between p_from and p_to and c.ad_account_id = p_account and cr.format = 'video'
    group by d.day
  )
  select d.day,
         round(d.spend / r.rate, 2),
         round(coalesce(d.purchase_value, 0) / r.rate, 2),
         d.impressions,
         coalesce(v.vimp, 0)::bigint,
         d.clicks,
         coalesce(d.link_clicks, 0)::bigint,
         coalesce(d.landing_page_views, 0)::bigint,
         coalesce(d.add_to_cart, 0)::bigint,
         coalesce(d.initiate_checkout, 0)::bigint,
         coalesce(d.purchases, 0),
         coalesce(d.video_3s_views, 0)::bigint,
         r.rate
  from flowmerce.ads_daily d
  cross join acc
  cross join lateral (select flowmerce.ads_rate_on(acc.workspace_id, acc.currency, d.day) as rate) r
  left join vid v on v.vday = d.day
  where d.level = 'account' and d.entity_id = p_account and d.day between p_from and p_to
  order by d.day
$$;

-- Per ad totals in US dollars for the windows cur, prev, d3, d7 and d14 (ad_id: Meta's ad id).
create or replace function flowmerce.ads_ad_windows(p_account uuid, p_from date, p_to date, p_prev_from date,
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

-- Store orders and sales per store-local day (shop_order: the amount when the order was placed;
-- cancelled and test orders left out), with orders of p_bulk_min or more counted apart.
create or replace function flowmerce.ads_store_days(p_store text, p_tz text, p_from date, p_to date, p_bulk_min numeric)
returns table (day date, orders bigint, sales numeric, bulk_orders bigint, bulk_amount numeric)
language sql stable security invoker set search_path = '' as $$
  select (o.src_created_at at time zone p_tz)::date,
         count(*),
         round(sum(o.total), 2),
         count(*) filter (where o.total >= p_bulk_min),
         round(coalesce(sum(o.total) filter (where o.total >= p_bulk_min), 0), 2)
  from flowmerce.shop_order o
  join flowmerce.store s on s.id = o.store_id
  where s.code = p_store
    and o.cancelled_at is null
    and not o.is_test
    and o.src_created_at >= (p_from::timestamp at time zone p_tz)
    and o.src_created_at <  ((p_to + 1)::timestamp at time zone p_tz)
  group by 1
  order by 1
$$;

-- Replace one kind of the Google account's figures for p_from..p_to in one step. For campaigns,
-- also the campaign and account totals in ads_daily. Returns the rows written.
create or replace function flowmerce.ads_g_replace(p_account uuid, p_kind text, p_from date, p_to date, p_rows jsonb)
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
  delete from flowmerce.ads_google_item_daily
   where ad_account_id = a.id and kind = p_kind and day between p_from and p_to;
  insert into flowmerce.ads_google_item_daily as t (workspace_id, store_id, ad_account_id, kind, item,
                                                    campaign_external_id, day, label, extra, spend, impressions,
                                                    clicks, purchases, value)
  select a.workspace_id, a.store_id, a.id, p_kind, x.item, coalesce(x.campaign_id, ''), x.day,
         left(coalesce(x.label, ''), 400), left(coalesce(x.extra, ''), 40), coalesce(x.spend, 0),
         coalesce(x.impressions, 0), coalesce(x.clicks, 0), coalesce(x.purchases, 0), coalesce(x.value, 0)
  from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as x(
    item text, campaign_id text, day date, label text, extra text, spend numeric, impressions bigint,
    clicks bigint, purchases numeric, value numeric)
  where x.day between p_from and p_to and length(coalesce(x.item, '')) between 1 and 400
  on conflict (ad_account_id, kind, item, campaign_external_id, day) do update set
    label       = excluded.label,
    extra       = excluded.extra,
    spend       = t.spend + excluded.spend,
    impressions = t.impressions + excluded.impressions,
    clicks      = t.clicks + excluded.clicks,
    purchases   = t.purchases + excluded.purchases,
    value       = t.value + excluded.value;
  get diagnostics n = row_count;

  if p_kind = 'campaign' then
    delete from flowmerce.ads_daily d
     where d.store_id = a.store_id and d.platform = a.platform and d.day between p_from and p_to
       and ((d.level = 'account' and d.entity_id = a.id)
            or (d.level = 'campaign'
                and d.entity_id in (select c.id from flowmerce.ads_campaign c where c.ad_account_id = a.id)));
    insert into flowmerce.ads_daily (workspace_id, store_id, day, level, entity_id, platform, currency, spend,
                                     impressions, clicks, purchases, purchase_value)
    select a.workspace_id, a.store_id, i.day, 'campaign', c.id, a.platform, a.currency, round(sum(i.spend), 2),
           sum(i.impressions), sum(i.clicks), sum(i.purchases), sum(i.value)
    from flowmerce.ads_google_item_daily i
    join flowmerce.ads_campaign c on c.ad_account_id = a.id and c.external_id = i.item
    where i.ad_account_id = a.id and i.kind = 'campaign' and i.day between p_from and p_to
    group by i.day, c.id;
    insert into flowmerce.ads_daily (workspace_id, store_id, day, level, entity_id, platform, currency, spend,
                                     impressions, clicks, purchases, purchase_value)
    select a.workspace_id, a.store_id, i.day, 'account', a.id, a.platform, a.currency, round(sum(i.spend), 2),
           sum(i.impressions), sum(i.clicks), sum(i.purchases), sum(i.value)
    from flowmerce.ads_google_item_daily i
    where i.ad_account_id = a.id and i.kind = 'campaign' and i.day between p_from and p_to
    group by i.day;
  end if;
  return n;
end $$;

-- Per day totals of the Google account in US dollars, oldest first.
create or replace function flowmerce.ads_g_days(p_account uuid, p_from date, p_to date)
returns table (day date, spend numeric, value numeric, purchases numeric, impressions bigint, clicks bigint)
language sql stable security invoker set search_path = '' as $$
  with acc as (select a.workspace_id, a.currency from flowmerce.ads_account a where a.id = p_account)
  select i.day,
         round(sum(i.spend) / flowmerce.ads_rate_on(acc.workspace_id, acc.currency, i.day), 2),
         round(sum(i.value) / flowmerce.ads_rate_on(acc.workspace_id, acc.currency, i.day), 2),
         sum(i.purchases), sum(i.impressions)::bigint, sum(i.clicks)::bigint
  from flowmerce.ads_google_item_daily i
  cross join acc
  where i.ad_account_id = p_account and i.kind = 'campaign' and i.day between p_from and p_to
  group by i.day, acc.workspace_id, acc.currency
  order by i.day
$$;

-- Per item totals of one kind (campaign, group, term, keyword, product) in US dollars.
create or replace function flowmerce.ads_g_sum(p_account uuid, p_kind text, p_from date, p_to date)
returns table (item text, campaign_id text, label text, extra text, spend numeric, value numeric,
               purchases numeric, impressions bigint, clicks bigint)
language sql stable security invoker set search_path = '' as $$
  with acc as (select a.workspace_id, a.currency from flowmerce.ads_account a where a.id = p_account)
  select i.item, i.campaign_external_id, max(i.label), max(i.extra),
         round(sum(i.spend / flowmerce.ads_rate_on(acc.workspace_id, acc.currency, i.day)), 2),
         round(sum(i.value / flowmerce.ads_rate_on(acc.workspace_id, acc.currency, i.day)), 2),
         sum(i.purchases), sum(i.impressions)::bigint, sum(i.clicks)::bigint
  from flowmerce.ads_google_item_daily i
  cross join acc
  where i.ad_account_id = p_account and i.kind = p_kind and i.day between p_from and p_to
  group by i.item, i.campaign_external_id
$$;

-- ================================================================ security (as for the rest)
revoke all on function
  flowmerce.ads_rate_on(uuid, text, date),
  flowmerce.ads_begin_sync(uuid),
  flowmerce.ads_end_sync(uuid, boolean, text, boolean, date, integer),
  flowmerce.ads_save_campaigns(uuid, jsonb),
  flowmerce.ads_save_groups(uuid, jsonb),
  flowmerce.ads_save_ads(uuid, jsonb),
  flowmerce.ads_save_lifetime(uuid, timestamptz, jsonb),
  flowmerce.ads_replace_daily(uuid, date, date, jsonb),
  flowmerce.ads_account_days(uuid, date, date),
  flowmerce.ads_ad_windows(uuid, date, date, date, date),
  flowmerce.ads_store_days(text, text, date, date, numeric),
  flowmerce.ads_g_replace(uuid, text, date, date, jsonb),
  flowmerce.ads_g_days(uuid, date, date),
  flowmerce.ads_g_sum(uuid, text, date, date)
from public, anon, authenticated;
grant execute on function
  flowmerce.ads_rate_on(uuid, text, date),
  flowmerce.ads_begin_sync(uuid),
  flowmerce.ads_end_sync(uuid, boolean, text, boolean, date, integer),
  flowmerce.ads_save_campaigns(uuid, jsonb),
  flowmerce.ads_save_groups(uuid, jsonb),
  flowmerce.ads_save_ads(uuid, jsonb),
  flowmerce.ads_save_lifetime(uuid, timestamptz, jsonb),
  flowmerce.ads_replace_daily(uuid, date, date, jsonb),
  flowmerce.ads_account_days(uuid, date, date),
  flowmerce.ads_ad_windows(uuid, date, date, date, date),
  flowmerce.ads_store_days(text, text, date, date, numeric),
  flowmerce.ads_g_replace(uuid, text, date, date, jsonb),
  flowmerce.ads_g_days(uuid, date, date),
  flowmerce.ads_g_sum(uuid, text, date, date)
to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'function' as kind, p.proname as name
from pg_proc p
where p.pronamespace = 'flowmerce'::regnamespace
  and p.proname in ('ads_rate_on', 'ads_begin_sync', 'ads_end_sync', 'ads_save_campaigns', 'ads_save_groups',
                    'ads_save_ads', 'ads_save_lifetime', 'ads_replace_daily', 'ads_account_days', 'ads_ad_windows',
                    'ads_store_days', 'ads_g_replace', 'ads_g_days', 'ads_g_sum')
union all
select 'table', table_name from information_schema.tables
where table_schema = 'flowmerce' and table_name = 'ads_google_item_daily'
union all
select 'rupee rate', valid_from::text || ': ' || rate::text from flowmerce.fx_rate
where from_currency = 'USD' and to_currency = 'INR'
order by 1, 2;
