-- =====================================================================================
-- Flowmerce · new database · Shipping > In production: where each waiting Shopify order is in production
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 7 Dec 2026): the In production page groups orders by days waiting; the owner also wants to see where
-- each order is now (planned, cutting, QC, press...). The ERP records every step against the order-book line, and a
-- Shopify order's lines carry its Shopify id (checked 7 Dec: of 4,745 Shopify lines from the last 60 days, 2,236 have
-- a plan, 1,536 cutting, 2,800 job work, 2,758 QC, 1,266 press, 2,499 handed to shop).
--
-- What it does, in one transaction (if anything fails, nothing at all is changed):
--   creates ONE new read-only view, flowmerce.order_production_stage: one row per Shopify order that has ERP
--   order-book lines from the last 180 days and that the ERP does not already show as fulfilled, cancelled or
--   refunded (sales.shopify_orders.shop_says: values fulfilled, marked done, cancelled, refunded or empty, counted
--   7 Dec). "marked done" stays in: the team marked it done, which may not mean sent; the page decides from
--   Shopify whether it still waits. No table is changed and no row is written. Nothing else reads it until Flowmerce is changed to.
--
-- Rights: the view runs with its owner's rights, like the team's own flowmerce.erp_order_link, so Flowmerce's
-- server account (service_role) is given this one view only, not the production and sales schemas. Nobody else
-- (anon, authenticated) can read it.
--
-- The steps, in the order an order-book line goes through them (rank: the higher, the further along):
--   0 no_step       nothing recorded yet
--   1 planned       production.ppc_plans
--   2 fabric_ready  production.fabric_ready
--   3 cutting       production.cutting
--   4 stitching     production.job_work (issued to a karigar)
--   5 qc            production.qc_checks
--   6 press         production.shopify_board_press (linked by sales order + SKU, not by line)
--   7 ready         production.order_book.shop_done_at (handed to the shop for dispatch)
-- A line is at the furthest step it has a record of. The ORDER is at its slowest line's step (an order cannot go
-- before its last piece is made); stage_at is when that line reached it.
-- Flags (production.shopify_board_status, the latest status per sales order + SKU, lines not yet ready):
--   waiting_for_printer  "Need from printer"
--   out_of_stock         "OOS"
-- A press record with a day but no time counts from midnight India time (the factory's time zone).
--
-- Written 2026-12-07. Undo: shipping_production_stage_rollback.sql
-- =====================================================================================

begin;

create or replace view flowmerce.order_production_stage with (security_invoker = false) as
with line as (        -- Shopify order-book lines of the last 180 days whose order the ERP does not show as closed
  select ob.id, ob.sales_order_id, ob.sku, ob.shop_done_at, so.shop_order_id, so.order_no
  from production.order_book ob
  join sales.shopify_orders so on so.id = ob.shopify_order_id
  where ob.src = 'SHP'
    and ob.order_date > current_date - 180
    and coalesce(so.shop_says, '') not in ('fulfilled', 'cancelled', 'refunded')
),
-- each step read once per table (not once per line), its latest time per line; a record without its own time:
-- when it was saved
press as (
  select p.sales_order_id, p.sku, max(coalesce(p.at_time, (p.date::timestamp at time zone 'Asia/Kolkata'), p.created_at)) as at
  from production.shopify_board_press p
  where p.sales_order_id in (select sales_order_id from line)
  group by 1, 2
),
qc as (
  select q.order_book_id as id, max(coalesce(q.date, q.created_at)) as at
  from production.qc_checks q where q.order_book_id in (select id from line) group by 1
),
stitching as (
  select j.order_book_id as id, max(coalesce(j.issue_date, j.created_at)) as at
  from production.job_work j where j.order_book_id in (select id from line) group by 1
),
cutting as (
  select c.order_book_id as id, max(coalesce(c.cut_date, c.created_at)) as at
  from production.cutting c where c.order_book_id in (select id from line) group by 1
),
fabric as (
  select f.order_book_id as id, max(coalesce(f.fabric_ready_at, f.created_at)) as at
  from production.fabric_ready f where f.order_book_id in (select id from line) group by 1
),
plan as (
  select pp.order_book_id as id, max(coalesce(pp.first_at, pp.at_time, pp.created_at)) as at
  from production.ppc_plans pp where pp.order_book_id in (select id from line) group by 1
),
step as (             -- each line's furthest step and when it got there
  select l.id, l.shop_order_id, l.order_no, l.sales_order_id, l.sku,
         coalesce(s.rank, 0) as rank, coalesce(s.stage, 'no_step') as stage, s.at
  from line l
  left join press     on press.sales_order_id = l.sales_order_id and press.sku = l.sku
  left join qc        on qc.id = l.id
  left join stitching on stitching.id = l.id
  left join cutting   on cutting.id = l.id
  left join fabric    on fabric.id = l.id
  left join plan      on plan.id = l.id
  left join lateral (
    select v.rank, v.stage, v.at
    from (values (7, 'ready', l.shop_done_at), (6, 'press', press.at), (5, 'qc', qc.at),
                 (4, 'stitching', stitching.at), (3, 'cutting', cutting.at), (2, 'fabric_ready', fabric.at),
                 (1, 'planned', plan.at)) v(rank, stage, at)
    where v.at is not null
    order by v.rank desc
    limit 1
  ) s on true
),
board_status as (     -- the latest board status per sales order + SKU
  select distinct on (b.sales_order_id, b.sku) b.sales_order_id, b.sku, b.status
  from production.shopify_board_status b
  where b.sales_order_id in (select sales_order_id from line)
  order by b.sales_order_id, b.sku, b.at_time desc nulls last, b.id desc
)
select st.code                                                              as store,
       nullif(regexp_replace(o.external_id, '\D', '', 'g'), '')::bigint     as order_id,
       s.order_no                                                           as erp_order_no,
       count(*)::int                                                        as lines,
       count(*) filter (where s.rank = 7)::int                              as lines_ready,
       (array_agg(s.stage order by s.rank, s.at nulls first))[1]            as stage,
       min(s.rank)                                                          as stage_rank,
       (array_agg(s.at order by s.rank, s.at nulls first))[1]               as stage_at,
       coalesce(bool_or(bs.status = 'Need from printer' and s.rank < 7), false) as waiting_for_printer,
       coalesce(bool_or(bs.status = 'OOS' and s.rank < 7), false)               as out_of_stock
from step s
join flowmerce.shop_order o on split_part(o.external_id, '/', 5) = s.shop_order_id    -- as flowmerce.erp_order_link
join flowmerce.store st on st.id = o.store_id
left join board_status bs on bs.sales_order_id = s.sales_order_id and bs.sku = s.sku
group by st.code, o.external_id, s.order_no;

comment on view flowmerce.order_production_stage is
  'Flowmerce Shipping > In production: per waiting Shopify order, the production step of its slowest line (ERP). Read-only.';
revoke all on flowmerce.order_production_stage from public, anon, authenticated;
grant select on flowmerce.order_production_stage to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: counts only, no order details
with v as (select * from flowmerce.order_production_stage)
select 'a. Flowmerce can read the view' as "check",
       has_table_privilege('service_role', 'flowmerce.order_production_stage', 'select')::text as "result"
union all
select 'b. step ' || stage_rank || ' ' || stage,
       count(*) || ' orders (printer ' || count(*) filter (where waiting_for_printer) ||
       ', out of stock ' || count(*) filter (where out_of_stock) || ')'
from v group by stage_rank, stage
union all
-- an order held at "no step" although some of its lines are ready: a removed or swapped line may be holding it
select 'c. no step but some lines ready', count(*)::text from v where stage = 'no_step' and lines_ready > 0
union all
-- Shopify lines the view cannot place: no link to sales.shopify_orders
select 'd. Shopify lines (180 days) without shopify_order_id', count(*)::text
from production.order_book where src = 'SHP' and order_date > current_date - 180 and shopify_order_id is null
union all
-- the exact words on the board, so the two flags can be checked
select 'e. board status "' || coalesce(status, '(empty)') || '"', count(*)::text
from production.shopify_board_status group by status
order by 1;
