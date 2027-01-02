-- =====================================================================================
-- Flowmerce · new database · Instagram props: India stock of each product, for the shoot's props list
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 29 Dec 2026): Instagram > Work tells the team which props to collect for a shoot; the owner chose the
-- India stock (planning.india_stock) as the figure beside each product. Plan: docs/plans/instagram-work-page.md.
--
-- What it does, in one transaction (if anything fails, nothing at all is changed):
--   creates ONE new read-only view, flowmerce.ig_prop_stock: one row per product of a store that is still in the shop
--   (store_id, handle) with
--     sizes            its live sizes (variants);
--     sizes_found      how many of them are in the stock copy, by SKU. A size with no SKU, or with
--                      no quantity in the copy, is not found. The page says when
--                      some are missing, because "not found" is not "none in stock";
--     units_for_sale   the sellable units (qty) of the sizes found, added up; empty when none is. A SKU shared by several
--                      sizes counts once;
--     as_of            the date of the stock copy (one copy from the ERP's Firestore, 14 Nov 2026).
--   No table is changed and no row is written. planning.india_stock has no store column: both brands read the same
--   figure for a SKU, as in flowmerce.order_stock.
--
-- Rights: the view runs with its owner's rights, like flowmerce.order_stock, so Flowmerce's server account
-- (service_role) is given this one view only, not the planning schema. Nobody else (anon, authenticated) can read it.
--
-- Written 2026-12-29. Undo: instagram_prop_stock_rollback.sql
-- =====================================================================================

begin;

create or replace view flowmerce.ig_prop_stock with (security_invoker = false) as
with india as (
  select i.sku, sum(i.qty) as qty, max(coalesce(i.updated_at, i.created_at)) as as_of
  from planning.india_stock i
  where i.qty is not null
  group by i.sku
),
size as (
  select p.store_id, p.handle, v.id as variant_id, india.sku as found_sku, india.qty, india.as_of,
         row_number() over (partition by p.store_id, p.handle, india.sku order by v.id) as nth
  from flowmerce.product p
  left join flowmerce.variant v on v.product_id = p.id and v.removed_at is null
  left join india on india.sku = nullif(v.sku, '')
  where p.removed_at is null
)
select store_id,
       handle,
       count(variant_id)::int                 as sizes,
       count(found_sku)::int                  as sizes_found,
       (sum(qty) filter (where nth = 1))::int as units_for_sale,
       max(as_of)                             as as_of
from size
group by store_id, handle;
comment on view flowmerce.ig_prop_stock is
  'Flowmerce Instagram props: India stock (planning.india_stock) of each product, the sizes found added up. Read-only.';
revoke all on flowmerce.ig_prop_stock from public, anon, authenticated;
grant select on flowmerce.ig_prop_stock to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: counts only
select 'a. Flowmerce can read the view' as "check",
       has_table_privilege('service_role', 'flowmerce.ig_prop_stock', 'select')::text as "result"
union all
select 'b. ' || st.code || ' products', count(*) || ', every size found: ' || count(*) filter (where v.sizes_found = v.sizes and v.sizes > 0)
       || ', some sizes: ' || count(*) filter (where v.sizes_found between 1 and v.sizes - 1) || ', none: ' || count(*) filter (where v.sizes_found = 0)
from flowmerce.ig_prop_stock v join flowmerce.store st on st.id = v.store_id group by st.code
union all
select 'c. newest date in the stock copy', coalesce(max(as_of)::date::text, 'none') from flowmerce.ig_prop_stock;
