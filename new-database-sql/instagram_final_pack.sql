-- =====================================================================================
-- Flowmerce · new database · Instagram content engine, part C: a post's final pack and its Amazon links
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 ("Build part C"; Flowmerce/docs/plans/instagram-content-engine.md). Needs instagram_calendar.sql and
-- instagram_script.sql first, and reads the product, variant and fba_stock tables the Sync job fills. Adds TWO NEW tables
-- and ONE view, and changes nothing that is there:
--   ig_pack            at most one row a post: the caption, hashtags, alt text, music mood and ready reply Flowmerce wrote
--                      (pack), the words it put in the post's own boxes (filled), whether it is being written, how often
--                      it was written and what it cost. try_id names the only try that may finish the row. Deleting a
--                      post deletes its row.
--   ig_amazon_link     the Amazon addresses the team pastes: one per store for its Amazon store page (handle ''), and one
--                      per product when somebody made a tagged (Amazon Attribution) link for it.
--   ig_amazon_listing  a view: each live product's Amazon numbers (ASIN) with what Amazon holds to sell. Read-only.
-- Until this file is run, a post says which file to run and works as before. Run it BEFORE switching
-- INSTAGRAM_CONTENT_ENGINE on.
-- Written 2026-12-22. Undo: instagram_final_pack_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_pack (
  post_id      uuid primary key references flowmerce.ig_post (id) on delete cascade,
  workspace_id uuid not null references flowmerce.workspace (id),
  state        text not null default 'none' check (state in ('none', 'writing', 'ready', 'failed')),
  ask          text check (ask is null or length(ask) <= 500),
  try_id       uuid not null,
  started_at   timestamptz,
  finished_at  timestamptz,
  pack         jsonb check (pack is null or jsonb_typeof(pack) = 'object'),
  filled       jsonb check (filled is null or jsonb_typeof(filled) = 'object'),
  notes        jsonb not null default '[]' check (jsonb_typeof(notes) = 'array'),
  writes       integer not null default 0 check (writes >= 0),
  cost_usd     numeric(10, 4) not null default 0,
  error        text check (error is null or length(error) <= 1000),
  version      integer not null default 1,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  check (state <> 'ready' or pack is not null)
);
comment on table flowmerce.ig_pack is
  'Flowmerce Instagram: the final pack Flowmerce wrote for a post. The post''s own caption, hashtags, alt_text and audio '
  'boxes are what counts; filled = the words last put in them, so a change made by a person is noticed and never '
  'overwritten. version rises with every change.';

create table if not exists flowmerce.ig_amazon_link (
  store_id   uuid not null references flowmerce.store (id),
  handle     text not null default '' check (length(handle) <= 300),
  url        text not null check (url like 'https://%' and length(url) <= 500),
  updated_by text,
  updated_at timestamptz not null default now(),
  primary key (store_id, handle)
);
comment on table flowmerce.ig_amazon_link is
  'Flowmerce Instagram: Amazon addresses pasted by the team. handle '''' = the store''s own Amazon store page; otherwise '
  'the product''s handle and its tagged (Amazon Attribution) link.';

create or replace view flowmerce.ig_amazon_listing with (security_invoker = false) as
select distinct
       p.store_id,
       p.handle,
       f.asin,
       f.seller_sku,
       f.fulfillable,
       f.as_of
from flowmerce.product p
join flowmerce.variant v on v.product_id = p.id and v.removed_at is null
join flowmerce.fba_stock f
  on f.store_id = p.store_id and (f.variant_id = v.id or f.seller_sku = v.sku)
where p.removed_at is null and f.asin is not null;
comment on view flowmerce.ig_amazon_listing is
  'Flowmerce Instagram: each live product''s Amazon numbers (ASIN), one row per seller SKU, with what Amazon holds to '
  'sell. Read-only.';

alter table flowmerce.ig_pack enable row level security;
alter table flowmerce.ig_amazon_link enable row level security;
revoke all on flowmerce.ig_pack, flowmerce.ig_amazon_link from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_pack, flowmerce.ig_amazon_link to service_role;
revoke all on flowmerce.ig_amazon_listing from public, anon, authenticated;
grant select on flowmerce.ig_amazon_listing to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from information_schema.columns
         where table_schema = 'flowmerce' and table_name = 'ig_pack') as "pack columns (16 expected)",
       (select count(*) from flowmerce.ig_pack) as "packs",
       (select count(*) from flowmerce.ig_amazon_link) as "Amazon links",
       (select count(distinct (store_id, handle)) from flowmerce.ig_amazon_listing) as "products with an Amazon number",
       (select count(*) from flowmerce.ig_post) as "posts (unchanged)";
