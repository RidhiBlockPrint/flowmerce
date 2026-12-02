-- =====================================================================================
-- Flowmerce · new database · catch up with Main's old-database files 119-122
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Written 1 Dec 2026 from the live API description of project xkpktnsdmpkwaingvdbd (read-only check).
-- Undo: main_catch_up_rollback.sql
--
-- Main added these files to the OLD database after the new-database work of 27 Nov. Checked against the
-- new database on 1 Dec:
--   118 FedEx tracking ............ already there (flowmerce.fedex_tracking has received_at etc.)   nothing to do
--   119 Amazon MCF AFTN ........... missing                                                          part A
--   120 Creative tags, seasons, rules  NOT here: run creative_tags.sql (the version kept on 1 Dec)
--   121 Creative collections ...... NOT here: run creative_tags.sql
--   122 CRO action owner .......... missing                                                          part B
--   123 Shopify payment status .... already there (shop_order / flow_board.financial_status)        nothing to do
--
-- Only adds tables and columns in schema `flowmerce`. Changes no existing data, renames nothing, drops nothing,
-- never touches the shared product / collection tables or any other schema.
--
-- Also: D. ads_save_ads keeps each ad's primary text, headline and link (Creative's hooks and product links).
-- Creative's tables (tags, seasons, rules, collections, briefs) are in creative_tags.sql, not here.
-- Until this file is run, on the new database CRO says which file to run when an owner is saved.
-- The old database is not touched.
-- =====================================================================================

begin;

-- ================================================================ A. Amazon MCF: AFTN numbers (old file 119)
-- TikTok Shop orders that Amazon ships through MCF reach Shopify with only Amazon's AFTN number. This table maps
-- AFTN -> MCF id + parcel, so the Shipping board can show those parcels' Amazon status. The code already reads it
-- on the new database; it stays empty until Flowmerce's MCF sheet copy is switched on there.
create table if not exists flowmerce.amazon_mcf_aftn (
  aftn         text primary key check (aftn ~ '^AFTN[0-9]+$'),   -- upper case
  sfo_id       text not null,                                    -- MCF id, as in amazon_mcf_packages.sfo_id
  package_key  text not null default '',                         -- parcel ('' until Amazon packs it)
  store        text check (store is null or store in ('RBP', 'CPC')),
  synced_at    timestamptz not null default now()
);
create index if not exists amazon_mcf_aftn_parcel on flowmerce.amazon_mcf_aftn (sfo_id, package_key);
comment on table flowmerce.amazon_mcf_aftn is 'Flowmerce Shipping: Amazon AFTN number -> MCF order and parcel (TikTok Shop orders shipped by MCF).';

-- ================================================================ B. CRO: who does each action, by when (old file 122)
alter table flowmerce.cro_recommendation
  add column if not exists owner    text,
  add column if not exists due_date date;
do $$ begin
  if not exists (select 1 from pg_constraint where conname = 'cro_recommendation_owner_len') then
    alter table flowmerce.cro_recommendation
      add constraint cro_recommendation_owner_len check (owner is null or length(owner) <= 200);
  end if;
end $$;
comment on column flowmerce.cro_recommendation.owner    is 'Flowmerce CRO: team or role that does this action (free text, no personal data).';
comment on column flowmerce.cro_recommendation.due_date is 'Flowmerce CRO: the day this action should be live; past it and not done = overdue.';

-- ================================================================ D. Ads: keep each ad's text (old file 120's ads.ads columns)
-- ads_creative already has primary_text, headline and link_url, but ads_save_ads (ads_functions.sql) never filled
-- them, so Creative could not read hooks or link ads to products. Same function as before, plus those three
-- columns (a later sync without them keeps what is saved).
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
                                           video_id, thumbnail_url, primary_text, headline, link_url, synced_at)
  select a.workspace_id, a.store_id, a.id, a.platform, x.creative_key, x.format, x.video_id, x.thumbnail_url,
         nullif(x.primary_text, ''), nullif(x.headline, ''), nullif(x.link_url, ''), coalesce(x.synced_at, now())
  from (select distinct on (k.creative_key) k.*
        from (select y.*, coalesce(nullif(y.creative_id, ''), 'ad:' || y.id) as creative_key
              from jsonb_to_recordset(coalesce(p_rows, '[]'::jsonb)) as y(
                id text, creative_id text, format text, video_id text, thumbnail_url text,
                primary_text text, headline text, link_url text, synced_at timestamptz)
              where coalesce(y.id, '') <> '') k
        order by k.creative_key) x
  on conflict (platform, external_id) do update set
    ad_account_id = excluded.ad_account_id,
    format        = coalesce(excluded.format, t.format),
    video_id      = coalesce(excluded.video_id, t.video_id),
    thumbnail_url = coalesce(excluded.thumbnail_url, t.thumbnail_url),
    primary_text  = coalesce(excluded.primary_text, t.primary_text),
    headline      = coalesce(excluded.headline, t.headline),
    link_url      = coalesce(excluded.link_url, t.link_url),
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

-- ================================================================ security: only the server's secret key (as for the rest)
alter table flowmerce.amazon_mcf_aftn enable row level security;
revoke all on flowmerce.amazon_mcf_aftn from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.amazon_mcf_aftn to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'table' as kind, table_name as name,
       (select count(*) from information_schema.columns c
         where c.table_schema = 'flowmerce' and c.table_name = t.table_name)::text as detail
from information_schema.tables t
where table_schema = 'flowmerce'
  and table_name = 'amazon_mcf_aftn'
union all
select 'column', 'cro_recommendation.' || column_name, data_type
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_recommendation' and column_name in ('owner', 'due_date')
order by 1, 2;
