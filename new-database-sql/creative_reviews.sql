-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > Customer words
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (redesign step 4, part C; docs/plans/creative-material.md). Two NEW tables; no existing row is read
-- or changed:
--   creative_review         the stores' reviews from Judge.me: stars, text, product and date. NO name, email or phone.
--   creative_review_theme   why people buy, worries and phrases, one row per product type, as Claude sorted them.
-- Security as for the other creative_* tables: row level security on, the server (service_role) only.
--
-- Written 2026-12-22. NOT run yet. Undo: creative_reviews_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.creative_review (
  workspace_id    uuid not null references flowmerce.workspace (id),
  store_id        uuid not null references flowmerce.store (id),
  review_id       text not null check (length(review_id) between 1 and 40),   -- Judge.me's number
  rating          smallint not null check (rating between 1 and 5),
  title           text not null default '' check (length(title) <= 200),
  body            text not null check (length(body) between 1 and 2000),
  product_handle  text check (product_handle is null or length(product_handle) <= 300),
  imported        boolean not null,                                           -- not marked as from a verified buyer: never quoted
  written_at      timestamptz,
  read_at         timestamptz not null default now(),
  primary key (store_id, review_id)
);
comment on table flowmerce.creative_review is
  'Flowmerce Creative Strategist > Customer words: reviews from Judge.me without the person who wrote them.';

create table if not exists flowmerce.creative_review_theme (
  workspace_id    uuid not null references flowmerce.workspace (id),
  store_id        uuid not null references flowmerce.store (id),
  product_type    text not null check (length(product_type) between 1 and 200),
  themes          jsonb not null check (jsonb_typeof(themes) = 'object'),      -- {reason: [{words, count, own}], worry: [...], phrases: [...]}
  reviews_used    integer not null check (reviews_used > 0),
  newest_review   timestamptz,                                                -- the last written review it was sorted from
  made_by         text not null default '' check (length(made_by) <= 200),
  made_at         timestamptz not null default now(),
  primary key (store_id, product_type)
);
comment on table flowmerce.creative_review_theme is
  'Flowmerce Creative Strategist > Customer words: themes of the reviews by product type. Ideas, not quotes.';

alter table flowmerce.creative_review       enable row level security;
alter table flowmerce.creative_review_theme enable row level security;
revoke all on flowmerce.creative_review, flowmerce.creative_review_theme from public, anon, authenticated;
grant select, insert, update on flowmerce.creative_review, flowmerce.creative_review_theme to service_role;
grant delete on flowmerce.creative_review to service_role;                    -- reviews the store hides or deletes later

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name in ('creative_review', 'creative_review_theme')
group by table_name order by 1;
