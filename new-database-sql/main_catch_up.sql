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
--   120 Creative tags, seasons, rules  missing (ad copy columns already in ads_creative)              part C
--   121 Creative collections ...... the shop's collections are already in flowmerce.collection and
--                                   product_collection (shared, read-only); only the tag columns    part C
--   122 CRO action owner .......... missing                                                          part B
--   123 Shopify payment status .... already there (shop_order / flow_board.financial_status)        nothing to do
--
-- Only adds tables and columns in schema `flowmerce`. Changes no existing data, renames nothing, drops nothing,
-- never touches the shared product / collection tables or any other schema.
--
-- Also: D. ads_save_ads keeps each ad's primary text, headline and link (Creative's hooks and product links), and
--       E. creative_brief, designer briefs for the new database's uuid concepts.
-- The matching code is commit "New database: Creative Strategist and CRO owners (gap 6)". Until this file is run,
-- on the new database CRO says which file to run when an owner is saved, and Creative's tag tabs answer
-- "tables not set up". The old database is not touched.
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

-- ================================================================ C. Creative Strategist (old files 120 and 121)
-- The shared product and collection tables stay read-only for Flowmerce. Flowmerce keeps only its OWN judgement
-- here: how each product and ad looks (Claude suggests, a person confirms), the season calendar and the
-- winner / loser rule per store.

create or replace function flowmerce.fm_creative_touch()
returns trigger language plpgsql set search_path = pg_catalog as $$
begin
  new.updated_at := now();
  return new;
end $$;

-- C1. What each Shopify product looks like (old creative.product, minus what the shared product table has)
create table if not exists flowmerce.creative_product_tag (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  handle        text not null check (handle ~ '^[a-z0-9][a-z0-9-]*$'),   -- flowmerce.product.handle
  print         text check (print in ('floral','paisley','buti','geometric','stripe_check','animal_bird',
                                      'botanical_leaf','abstract','solid','mixed','other')),
  color         text check (color in ('indigo_blue','red','pink','green','yellow_mustard','orange','purple',
                                      'white_cream','beige_natural','grey','black','multicolor','other')),
  category      text check (category in ('bedding','quilts','table_linen','kitchen_linen','cushion_covers',
                                         'curtains','bath','apparel','accessories','other')),
  season_fit    text check (season_fit in ('winter','spring','summer','fall','holiday','all_season')),
  source        text check (source in ('ai', 'manual')),                -- null = not tagged yet
  confirmed     boolean not null default false,
  note          text not null default '',
  model         text not null default '',
  tagged_at     timestamptz,
  updated_at    timestamptz not null default now(),
  primary key (store_id, handle)
);
comment on table flowmerce.creative_product_tag is 'Flowmerce Creative: print, color, category and season fit of each product (Claude suggests, a person confirms). Product facts come from flowmerce.product.';
drop trigger if exists creative_product_tag_touch on flowmerce.creative_product_tag;
create trigger creative_product_tag_touch before update on flowmerce.creative_product_tag
  for each row execute function flowmerce.fm_creative_touch();

-- C2. Hook, visual, print, color, category and product of one ad (old creative.ad_tag + 121's two columns)
create table if not exists flowmerce.creative_ad_tag (
  ad_id           uuid primary key references flowmerce.ads_ad (id) on delete cascade,
  workspace_id    uuid not null references flowmerce.workspace (id),
  store_id        uuid not null references flowmerce.store (id),
  hook_type       text check (hook_type in ('problem_solution','craft_story','social_proof','offer_discount',
                                            'gift_idea','seasonal_moment','question','before_after',
                                            'product_feature','aesthetic_mood','other')),
  hook_text       text not null default '' check (length(hook_text) <= 300),
  visual_style    text check (visual_style in ('lifestyle_room','product_flatlay','close_up_texture',
                                               'making_process','ugc_person','model_styling','text_graphic','other')),
  print           text check (print in ('floral','paisley','buti','geometric','stripe_check','animal_bird',
                                        'botanical_leaf','abstract','solid','mixed','other')),
  color           text check (color in ('indigo_blue','red','pink','green','yellow_mustard','orange','purple',
                                        'white_cream','beige_natural','grey','black','multicolor','other')),
  category        text check (category is null or category in ('bedding','quilts','table_linen','kitchen_linen',
                                        'cushion_covers','curtains','bath','apparel','accessories','other')),
  product_handle  text check (product_handle is null or product_handle ~ '^[a-z0-9][a-z0-9-]*$'),
  source          text not null check (source in ('ai', 'manual')),
  confirmed       boolean not null default false,
  note            text not null default '',
  model           text not null default '',
  updated_at      timestamptz not null default now()
);
create index if not exists creative_ad_tag_store on flowmerce.creative_ad_tag (store_id);
comment on table flowmerce.creative_ad_tag is 'Flowmerce Creative: hook, visual, print, color, category and product of one ad. Format and copy come from ads_creative.';
drop trigger if exists creative_ad_tag_touch on flowmerce.creative_ad_tag;
create trigger creative_ad_tag_touch before update on flowmerce.creative_ad_tag
  for each row execute function flowmerce.fm_creative_touch();

-- C3. Season calendar per store: an ad's season is the season of its first day with impressions
create table if not exists flowmerce.creative_season (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  season        text not null check (season in ('winter','spring','summer','fall','holiday')),
  start_mmdd    text not null check (start_mmdd ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
  end_mmdd      text not null check (end_mmdd   ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
  primary key (store_id, season)
);
comment on table flowmerce.creative_season is 'Flowmerce Creative: season date ranges per store (ranges may wrap past New Year).';
insert into flowmerce.creative_season (workspace_id, store_id, season, start_mmdd, end_mmdd)
select s.workspace_id, s.id, v.season, v.start_mmdd, v.end_mmdd
from flowmerce.store s
cross join (values ('winter','01-01','02-29'), ('spring','03-01','05-31'), ('summer','06-01','08-31'),
                   ('fall','09-01','11-14'), ('holiday','11-15','12-31')) as v(season, start_mmdd, end_mmdd)
where s.code in ('RBP', 'CPC')
on conflict (store_id, season) do nothing;

-- C4. Winner / loser rule per store (spend in the ad account currency: INR for Ridhi, USD for CPC)
create table if not exists flowmerce.creative_rule (
  store_id         uuid primary key references flowmerce.store (id),
  workspace_id     uuid not null references flowmerce.workspace (id),
  min_spend        numeric(14,2) not null check (min_spend >= 0),
  min_impressions  integer       not null check (min_impressions >= 0),
  target_roas      numeric(8,2)  not null check (target_roas >= 0),
  breakeven_roas   numeric(8,2)  not null check (breakeven_roas >= 0),
  updated_by       text,
  updated_at       timestamptz not null default now(),
  constraint creative_rule_breakeven_not_above_target check (breakeven_roas <= target_roas)
);
comment on table flowmerce.creative_rule is 'Flowmerce Creative: winner = enough spend and impressions and ROAS >= target; loser = enough data and ROAS < break-even.';
insert into flowmerce.creative_rule (store_id, workspace_id, min_spend, min_impressions, target_roas, breakeven_roas)
select s.id, s.workspace_id, v.min_spend, 1000, 2.0, 1.0
from flowmerce.store s
join (values ('RBP', 1000), ('CPC', 50)) as v(code, min_spend) on v.code = s.code
on conflict (store_id) do nothing;
drop trigger if exists creative_rule_touch on flowmerce.creative_rule;
create trigger creative_rule_touch before update on flowmerce.creative_rule
  for each row execute function flowmerce.fm_creative_touch();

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

-- ================================================================ E. Creative: designer briefs (old creative.brief)
-- Concepts on this database are flowmerce.creative_concept (uuid ids), so their briefs need their own table.
create table if not exists flowmerce.creative_brief (
  id               uuid primary key default gen_random_uuid(),
  workspace_id     uuid not null references flowmerce.workspace (id),
  store_id         uuid not null references flowmerce.store (id),
  concept_id       uuid not null references flowmerce.creative_concept (id) on delete cascade,
  brief_type       text not null default 'ad' check (brief_type in ('ad', 'landing_page', 'content', 'email')),
  target_platform  text check (target_platform is null or target_platform in ('meta', 'google', 'shopify', 'email')),
  body_md          text not null check (length(btrim(body_md)) between 1 and 20000),
  requirements     jsonb not null default '{}'::jsonb,
  status           text not null default 'draft' check (status in ('draft', 'approved', 'in_use', 'done', 'rejected')),
  approved_by      text,
  approved_at      timestamptz,
  created_by       text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint creative_brief_approved_has_approver check (
    (status in ('draft', 'rejected')) or (approved_by is not null and approved_at is not null))
);
create index if not exists creative_brief_concept on flowmerce.creative_brief (concept_id, created_at desc);
comment on table flowmerce.creative_brief is 'Flowmerce Creative: what a designer is asked to make for a concept (markdown); approved by a person.';
drop trigger if exists creative_brief_touch on flowmerce.creative_brief;
create trigger creative_brief_touch before update on flowmerce.creative_brief
  for each row execute function flowmerce.fm_creative_touch();

-- ================================================================ security: only the server's secret key (as for the rest)
alter table flowmerce.creative_brief enable row level security;
revoke all on flowmerce.creative_brief from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.creative_brief to service_role;
alter table flowmerce.amazon_mcf_aftn      enable row level security;
alter table flowmerce.creative_product_tag enable row level security;
alter table flowmerce.creative_ad_tag      enable row level security;
alter table flowmerce.creative_season      enable row level security;
alter table flowmerce.creative_rule        enable row level security;
revoke all on flowmerce.amazon_mcf_aftn, flowmerce.creative_product_tag, flowmerce.creative_ad_tag,
              flowmerce.creative_season, flowmerce.creative_rule
  from public, anon, authenticated;
grant select, insert, update, delete
  on flowmerce.amazon_mcf_aftn, flowmerce.creative_product_tag, flowmerce.creative_ad_tag,
     flowmerce.creative_season, flowmerce.creative_rule
  to service_role;
revoke all on function flowmerce.fm_creative_touch() from public, anon, authenticated;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'table' as kind, table_name as name,
       (select count(*) from information_schema.columns c
         where c.table_schema = 'flowmerce' and c.table_name = t.table_name)::text as detail
from information_schema.tables t
where table_schema = 'flowmerce'
  and table_name in ('amazon_mcf_aftn', 'creative_product_tag', 'creative_ad_tag', 'creative_season', 'creative_rule',
                     'creative_brief')
union all
select 'column', 'cro_recommendation.' || column_name, data_type
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_recommendation' and column_name in ('owner', 'due_date')
union all
select 'seed rows', 'creative_season', count(*)::text from flowmerce.creative_season
union all
select 'seed rows', 'creative_rule', count(*)::text from flowmerce.creative_rule
order by 1, 2;
