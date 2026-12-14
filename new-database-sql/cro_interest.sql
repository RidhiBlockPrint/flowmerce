-- =====================================================================================
-- Flowmerce · new database · CRO Customer interest (phase 1)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE table (Flowmerce/docs/plans/cro-customer-interest.md, owner approved phase 1 on 14 Dec 2026):
--   * flowmerce.cro_interest_week: one row per store and whole week (Monday to Sunday, the store's own time):
--     `products` per Shopify product id (title, category words, GA4 product views and add-to-carts, units and
--     sales in cents before discounts from the week's orders), `site_search` (what was typed in the store's search box, GA4) and
--     `google` (the Google searches that showed the store, Search Console). No customer details.
--     Saving the same store and week again overwrites the row. Rows older than 400 days are removed by the job.
-- Read only with CRO_INTEREST_READ=on. Changes no existing table or data. The last statement prints a short report.
-- Written 2026-12-14. Undo: cro_interest_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.cro_interest_week (
  workspace_id     uuid not null references flowmerce.workspace (id),
  store_id         uuid not null references flowmerce.store (id),
  week_start       date not null,                                     -- Monday, store's own time
  products         jsonb not null default '{}',                       -- product id -> {t, k, v, c, u, n}
  site_search      jsonb not null default '{}',                       -- search term -> searches
  google           jsonb not null default '{}',                       -- Google search -> showings
  unmatched_views  integer not null default 0,                        -- GA4 views without a Shopify product id
  orders           integer not null default 0,                        -- orders in the week (cancelled left out)
  currency         text not null default 'USD' check (length(currency) between 3 and 8),
  states           jsonb not null default '{}',                       -- {"ga4": "ok", "gsc": "ok"} or why not
  read_at          timestamptz not null default now(),
  primary key (store_id, week_start)
);

comment on table flowmerce.cro_interest_week is
  'Flowmerce CRO Customer interest: product views, add-to-carts, sales and searches per store and week.';

alter table flowmerce.cro_interest_week enable row level security;
revoke all on flowmerce.cro_interest_week from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.cro_interest_week to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", count(*) as "columns"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'cro_interest_week'
group by table_name;
