-- =====================================================================================
-- Flowmerce central database · 121 · Creative Strategist: ads tied to collections and products
-- Safe to run more than once. Needs 120 (creative.product, creative.ad_tag).
--
-- Most ads link to a Shopify collection page (/collections/quilts), not to one product, so an ad is
-- tied to its products in two ways:
--   creative.collection         each store's Shopify collections and the product handles in them
--   creative.ad_tag.category    the ad's category (Claude, or set by hand)
--   creative.ad_tag.product_handle  the one product the ad shows, when that is clear (else null)
-- The ad's collection itself comes from its link (ads.ads.link_url) and is not stored twice.
-- No personal data.
-- =====================================================================================

-- ---------------------------------------------------------------- collection
create table if not exists creative.collection (
  store            text not null references ops.stores(id),
  handle           text not null check (handle ~ '^[a-z0-9][a-z0-9-]*$'),
  title            text not null default '',
  product_handles  text[] not null default '{}',     -- the collection's products (first 250)
  synced_at        timestamptz not null default now(),
  primary key (store, handle)
);
comment on table creative.collection is 'Each store''s Shopify collections with their product handles, read with the products. An ad linking to /collections/<handle> is compared by that collection.';

-- ---------------------------------------------------------------- ad_tag: category and product
alter table creative.ad_tag add column if not exists category text;
alter table creative.ad_tag add column if not exists product_handle text;

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'ad_tag_category_allowed') then
    alter table creative.ad_tag add constraint ad_tag_category_allowed check (category is null or category in
      ('bedding','quilts','table_linen','kitchen_linen','cushion_covers','curtains','bath','apparel','accessories','other'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'ad_tag_product_handle_shape') then
    alter table creative.ad_tag add constraint ad_tag_product_handle_shape check (product_handle is null or product_handle ~ '^[a-z0-9][a-z0-9-]*$');
  end if;
end $$;

comment on column creative.ad_tag.category is 'The ad''s product category, from Claude or set by hand; used before the linked product''s or collection''s category.';
comment on column creative.ad_tag.product_handle is 'The one Shopify product the ad shows, when that is clear. Null means a range or not known.';

-- ---------------------------------------------------------------- security (same rules as 120)
alter table creative.collection enable row level security;
revoke all on creative.collection from public;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    execute 'grant select, insert, update, delete on creative.collection to service_role';
  end if;
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on creative.collection from anon, authenticated';
  end if;
  if exists (select 1 from pg_roles where rolname = 'flowmerce_app') then
    execute 'grant select, insert, update, delete on creative.collection to flowmerce_app';
  end if;
end $$;

-- ---------------------------------------------------------------- bookkeeping
insert into ops.schema_migrations (file, note)
values ('121_creative_collections.sql', 'creative.collection; ad_tag.category and ad_tag.product_handle')
on conflict (file) do update set applied_at = now();

notify pgrst, 'reload schema';
