-- =====================================================================================
-- Flowmerce · new database · Shipping order journey: stock in India and at Amazon for each item of an order
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 12 Dec 2026): searching an order on Shipping > Overview opens its whole journey; the owner wants the
-- journey to show, for each item, the stock in India and the stock at Amazon (FBA, used for MCF orders). The owner
-- chose the tables: planning.india_stock (India) and flowmerce.fba_stock (Amazon).
-- Checked 12 Dec: planning.india_stock has one row per SKU (3,915 rows, 3,915 SKUs, 38,113 qty), copied once from the
-- ERP's Firestore on 14 Nov 2026 and not updated since. The owner chose to show it with its date ("as of 14 Nov").
-- Which number is the stock (checked 12 Dec, counts only): qty is whole sellable units. In all 1,064 rows packed in
-- sets (pack > 1) qty = pieces / pack rounded down; in 2,841 of the 2,851 rows sold singly (pack = 1) qty = pieces.
-- So qty is the figure set beside an order's quantity; pack (pieces per set) and pieces (loose pieces) come with it.
-- planning.india_stock has no store column: both brands read the same India figure for a SKU.
--
-- What it does, in one transaction (if anything fails, nothing at all is changed):
--   creates ONE new read-only view, flowmerce.order_stock: one row per Shopify order line (store code, order name,
--   SKU, product and quantity) with
--     India:  qty (sellable units), pack, pieces and status (the listing state: Listed, Need Listing...) from
--             planning.india_stock, matched by SKU, and the date of that copy;
--     Amazon: fulfillable, inbound and reserved from flowmerce.fba_stock of the order's own store, matched by
--             variant or seller SKU, and Amazon's own "as of" time.
--   A SKU with no stock row shows nothing (not 0): "not found" is not "none in stock". If a SKU ever has more than
--   one row, the rows are added up and counted (india_rows, amazon_rows), never silently doubled or dropped.
--   No table is changed and no row is written. Nothing reads it until Flowmerce's order journey asks for one order.
--
-- Flowmerce asks for one order at a time (store + order name), which the index shop_order_name answers.
--
-- Rights: the view runs with its owner's rights, like flowmerce.order_production_stage, so Flowmerce's server
-- account (service_role) is given this one view only, not the planning schema. Nobody else (anon, authenticated)
-- can read it.
--
-- Written 2026-12-12. Undo: shipping_order_stock_rollback.sql
-- =====================================================================================

begin;

create or replace view flowmerce.order_stock with (security_invoker = false) as
select st.code                      as store,
       o.name                       as order_name,
       ol.external_id               as line_id,
       nullif(ol.sku, '')           as sku,
       ol.title,
       ol.variant_title,
       ol.quantity,
       ol.fulfilled_quantity,
       india.qty                    as india_qty,
       india.pack                   as india_pack,
       india.pieces                 as india_pieces,
       india.status                 as india_status,
       india.as_of                  as india_as_of,
       india.rows                   as india_rows,
       amazon.fulfillable           as amazon_fulfillable,
       amazon.inbound               as amazon_inbound,
       amazon.reserved              as amazon_reserved,
       amazon.as_of                 as amazon_as_of,
       amazon.rows                  as amazon_rows
from flowmerce.order_line ol
join flowmerce.shop_order o on o.id = ol.order_id
join flowmerce.store st on st.id = o.store_id
left join lateral (
  select sum(i.qty)::int as qty,
         max(i.pack)::int as pack,
         sum(i.pieces)::int as pieces,
         string_agg(distinct nullif(i.status, ''), ', ') as status,
         max(coalesce(i.updated_at, i.created_at)) as as_of,
         count(*)::int as rows
  from planning.india_stock i
  where i.sku = nullif(ol.sku, '')
  having count(*) > 0
) india on true
left join lateral (
  select sum(f.fulfillable)::int as fulfillable,
         sum(f.inbound)::int as inbound,
         sum(f.reserved)::int as reserved,
         max(f.as_of) as as_of,
         count(*)::int as rows
  from flowmerce.fba_stock f
  where f.store_id = o.store_id
    and (f.variant_id = ol.variant_id or f.seller_sku = nullif(ol.sku, ''))
  having count(*) > 0
) amazon on true;

comment on view flowmerce.order_stock is
  'Flowmerce Shipping order journey: per Shopify order line, stock in India (planning.india_stock) and at Amazon (flowmerce.fba_stock). Read-only.';
revoke all on flowmerce.order_stock from public, anon, authenticated;
grant select on flowmerce.order_stock to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: counts only, no order details
-- (matched straight from the tables, not through the view, so 60 days of lines are counted in one pass)
with recent as (     -- order lines of the last 60 days, both brands
  select ol.id, nullif(ol.sku, '') as sku, ol.variant_id, o.store_id, st.code as store
  from flowmerce.order_line ol
  join flowmerce.shop_order o on o.id = ol.order_id and o.src_created_at > now() - interval '60 days'
  join flowmerce.store st on st.id = o.store_id
),
newest as (          -- the newest order, to check the view answers for one order as Flowmerce will ask
  select st.code as store, o.name from flowmerce.shop_order o join flowmerce.store st on st.id = o.store_id
  order by o.src_created_at desc nulls last limit 1
)
select 'a. Flowmerce can read the view' as "check",
       has_table_privilege('service_role', 'flowmerce.order_stock', 'select')::text as "result"
union all
select 'a2. the view answers for the newest order',
       (select count(*) from flowmerce.order_stock v, newest n where v.store = n.store and v.order_name = n.name) || ' lines'
union all
select 'b. ' || store || ' order lines (60 days)', count(*) || ' lines, ' || count(sku) || ' with a SKU'
from recent group by store
union all
select 'c. ' || store || ' lines found in India stock', count(*)::text
from recent r where exists (select 1 from planning.india_stock i where i.sku = r.sku) group by store
union all
select 'c2. India SKUs with more than one row', count(*)::text
from (select sku from planning.india_stock group by sku having count(*) > 1) d
union all
select 'd. ' || store || ' lines found in Amazon stock (own store)', count(*)::text
from recent r
where exists (select 1 from flowmerce.fba_stock f where f.store_id = r.store_id and f.seller_sku = r.sku)
   or exists (select 1 from flowmerce.fba_stock f where f.store_id = r.store_id and f.variant_id = r.variant_id)
group by store
union all
-- if d is much lower than e, Amazon stock is filed under another store and the match needs changing
select 'e. ' || store || ' lines found in Amazon stock of ANY store', count(*)::text
from recent r
where exists (select 1 from flowmerce.fba_stock f where f.seller_sku = r.sku)
   or exists (select 1 from flowmerce.fba_stock f where f.variant_id = r.variant_id)
group by store
union all
select 'f. India stock copied', min(coalesce(updated_at, created_at))::date || ' to ' || max(coalesce(updated_at, created_at))::date
from planning.india_stock
union all
select 'g. Amazon stock as of', min(as_of)::date || ' to ' || max(as_of)::date || ' (' || count(*) || ' rows)'
from flowmerce.fba_stock
union all
-- the three numbers, to compare with the 12 Dec check above
select 'h. India stock totals', 'pack ' || sum(pack)::bigint || ', pieces ' || sum(pieces)::bigint || ', qty ' || sum(qty)::bigint
from planning.india_stock
order by 1;
