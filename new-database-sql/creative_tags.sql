-- =====================================================================================
-- Flowmerce · new database · Creative Strategist tables (Phase 2 for Creative)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Run cro_ads_creative_columns.sql first (it creates creative_concept, which creative_brief links to).
--
-- The old database keeps Creative in schema `creative` (db/central/116, 120, 121). The new design has only
-- creative_concept, so the tag pages (Products, Ad tags, Rules), Insights and designer briefs had nowhere to
-- live. This adds their tables with the new database's conventions: a `creative_` prefix, workspace_id and
-- store_id (uuid) instead of the old store code, row level security on, and access for service_role only.
--
--   creative_product     one row per Shopify product: Claude's / the team's print, colour, category, season
--   creative_ad_tag      one row per ad (ad_id = the platform's ad id, ads_ad.external_id): hook, visual, ...
--   creative_season      the store's season calendar (start / end as MM-DD)
--   creative_rule        the store's winner / loser thresholds (one row per store)
--   creative_collection  Shopify collections and their product handles
--   creative_brief       designer briefs written from a saved concept (creative_concept)
--
-- Seeds the default seasons and rules for stores RBP and CPC (only where none exist yet).
-- Changes no existing table. Data from the old database is copied separately (scripts/copy_creative_tags.py).
-- Undo: creative_tags_rollback.sql
-- =====================================================================================

begin;

-- ---------------------------------------------------------------- products and their tags
create table if not exists flowmerce.creative_product (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  handle        text not null check (handle ~ '^[a-z0-9][a-z0-9-]*$'),
  title         text not null default '',
  product_type  text not null default '',
  image_url     text,
  url           text,
  active        boolean not null default true,
  print         text check (print in ('floral','paisley','buti','geometric','stripe_check','animal_bird',
                                      'botanical_leaf','abstract','solid','mixed','other')),
  color         text check (color in ('indigo_blue','red','pink','green','yellow_mustard','orange','purple',
                                      'white_cream','beige_natural','grey','black','multicolor','other')),
  category      text check (category in ('bedding','quilts','table_linen','kitchen_linen','cushion_covers',
                                         'curtains','bath','apparel','accessories','other')),
  season_fit    text check (season_fit in ('winter','spring','summer','fall','holiday','all_season')),
  source        text check (source in ('ai', 'manual')),            -- empty = not tagged yet
  confirmed     boolean not null default false,
  note          text not null default '',
  model         text not null default '',
  synced_at     timestamptz not null default now(),
  tagged_at     timestamptz,
  primary key (store_id, handle)
);
comment on table flowmerce.creative_product is
  'Flowmerce Creative Strategist: the store''s products (from Shopify) with their print, colour, category and season tags.';

-- ---------------------------------------------------------------- ad tags
create table if not exists flowmerce.creative_ad_tag (
  ad_id           text primary key check (length(ad_id) between 1 and 100),  -- ads_ad.external_id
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
comment on table flowmerce.creative_ad_tag is
  'Flowmerce Creative Strategist: each ad''s hook, visual, print, colour and product (Claude''s or the team''s).';

-- ---------------------------------------------------------------- season calendar and rules
create table if not exists flowmerce.creative_season (
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  season        text not null check (season in ('winter','spring','summer','fall','holiday')),
  start_mmdd    text not null check (start_mmdd ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
  end_mmdd      text not null check (end_mmdd ~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$'),
  primary key (store_id, season)
);
comment on table flowmerce.creative_season is 'Flowmerce Creative Strategist: the store''s season calendar.';

create table if not exists flowmerce.creative_rule (
  store_id         uuid primary key references flowmerce.store (id),
  workspace_id     uuid not null references flowmerce.workspace (id),
  min_spend        numeric(14,2) not null check (min_spend >= 0),          -- ad account currency
  min_impressions  integer not null check (min_impressions >= 0),
  target_roas      numeric(8,2) not null check (target_roas >= 0),
  breakeven_roas   numeric(8,2) not null check (breakeven_roas >= 0),
  updated_by       text,
  updated_at       timestamptz not null default now(),
  constraint creative_rule_breakeven_not_above_target check (breakeven_roas <= target_roas)
);
comment on table flowmerce.creative_rule is
  'Flowmerce Creative Strategist: when an ad counts as a winner or a loser (one row per store).';

-- ---------------------------------------------------------------- collections
create table if not exists flowmerce.creative_collection (
  workspace_id     uuid not null references flowmerce.workspace (id),
  store_id         uuid not null references flowmerce.store (id),
  handle           text not null check (handle ~ '^[a-z0-9][a-z0-9-]*$'),
  title            text not null default '',
  product_handles  text[] not null default '{}',      -- the collection's products (first 250)
  synced_at        timestamptz not null default now(),
  primary key (store_id, handle)
);
comment on table flowmerce.creative_collection is 'Flowmerce Creative Strategist: Shopify collections and their products.';

-- ---------------------------------------------------------------- designer briefs
create table if not exists flowmerce.creative_brief (
  id               bigint generated always as identity primary key,
  concept_id       uuid not null references flowmerce.creative_concept (id) on delete cascade,
  brief_type       text not null default 'ad'
                   check (brief_type in ('ad', 'landing_page', 'content', 'email')),
  target_platform  text check (target_platform is null or target_platform in ('meta', 'google', 'shopify', 'email')),
  body_md          text not null check (length(btrim(body_md)) between 1 and 20000),
  requirements     jsonb not null default '{}'::jsonb,   -- sizes, length, must-say and must-not-say
  status           text not null default 'draft'
                   check (status in ('draft', 'approved', 'in_use', 'done', 'rejected')),
  approved_by      text,
  approved_at      timestamptz,
  created_by       text,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint creative_brief_approved_has_approver check (
    (status in ('draft', 'rejected')) or (approved_by is not null and approved_at is not null))
);
create index if not exists creative_brief_concept on flowmerce.creative_brief (concept_id, created_at desc);
comment on table flowmerce.creative_brief is 'Flowmerce Creative Strategist: designer briefs Claude wrote from a saved concept.';

-- ---------------------------------------------------------------- updated_at kept by the database
create or replace function flowmerce.creative_touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists creative_ad_tag_updated_at on flowmerce.creative_ad_tag;
create trigger creative_ad_tag_updated_at before update on flowmerce.creative_ad_tag
  for each row execute function flowmerce.creative_touch_updated_at();
drop trigger if exists creative_rule_updated_at on flowmerce.creative_rule;
create trigger creative_rule_updated_at before update on flowmerce.creative_rule
  for each row execute function flowmerce.creative_touch_updated_at();
drop trigger if exists creative_brief_updated_at on flowmerce.creative_brief;
create trigger creative_brief_updated_at before update on flowmerce.creative_brief
  for each row execute function flowmerce.creative_touch_updated_at();

-- ---------------------------------------------------------------- defaults for RBP and CPC
insert into flowmerce.creative_season (workspace_id, store_id, season, start_mmdd, end_mmdd)
select s.workspace_id, s.id, v.season, v.start_mmdd, v.end_mmdd
from flowmerce.store s
cross join (values ('winter','01-01','02-29'), ('spring','03-01','05-31'), ('summer','06-01','08-31'),
                   ('fall','09-01','11-14'), ('holiday','11-15','12-31')) as v(season, start_mmdd, end_mmdd)
where s.code in ('RBP', 'CPC')
on conflict (store_id, season) do nothing;

insert into flowmerce.creative_rule (store_id, workspace_id, min_spend, min_impressions, target_roas, breakeven_roas)
select s.id, s.workspace_id, v.min_spend, 1000, 2.0, 1.0
from flowmerce.store s
join (values ('RBP', 1000), ('CPC', 50)) as v(code, min_spend) on v.code = s.code
on conflict (store_id) do nothing;

-- ---------------------------------------------------------------- security (as for the rest)
alter table flowmerce.creative_product    enable row level security;
alter table flowmerce.creative_ad_tag     enable row level security;
alter table flowmerce.creative_season     enable row level security;
alter table flowmerce.creative_rule       enable row level security;
alter table flowmerce.creative_collection enable row level security;
alter table flowmerce.creative_brief      enable row level security;
revoke all on flowmerce.creative_product, flowmerce.creative_ad_tag, flowmerce.creative_season,
              flowmerce.creative_rule, flowmerce.creative_collection, flowmerce.creative_brief
  from public, anon, authenticated;
grant select, insert, update, delete
  on flowmerce.creative_product, flowmerce.creative_ad_tag, flowmerce.creative_season,
     flowmerce.creative_rule, flowmerce.creative_collection, flowmerce.creative_brief
  to service_role;
revoke execute on function flowmerce.creative_touch_updated_at() from public, anon, authenticated;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select t.table_name as "table",
       (select count(*) from information_schema.columns c
         where c.table_schema = 'flowmerce' and c.table_name = t.table_name) as "columns"
from information_schema.tables t
where t.table_schema = 'flowmerce'
  and t.table_name in ('creative_product', 'creative_ad_tag', 'creative_season', 'creative_rule',
                       'creative_collection', 'creative_brief')
order by 1;
