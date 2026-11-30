-- =====================================================================================
-- Flowmerce · new database · Shipping board: Shopify's own evidence, read the way the old database read it
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (MIGRATION_PLAN.md, "Gap 2: what was found", checked 30 Nov 2026): on the new database the Shipping board
-- showed far more "critical" parcels than the old one (149 vs 39 after the Amazon history copy) and almost no
-- "invalid tracking" (6 vs 117). The view flow_board read Shopify's data differently from the old database:
--   (a) a fulfilment Shopify had marked delivered (fulfillment.delivered_at) lost its delivery when Shopify later
--       showed another word (NOT_DELIVERED): 4 DHL parcels delivered 8-12 Oct looked late;
--   (b) Shopify's FULFILLED with no carrier word at all (a label, nothing scanned) read as "in transit", so the
--       board aged it as a late parcel instead of flagging invalid tracking (103 parcels);
--   (c) no parcel had a last scan time (the new import never writes tracking.last_scan_at), so the board counted
--       days from dispatch even when Shopify had a scan yesterday (34 parcels).
--
-- What it does, in one transaction (if anything fails, nothing at all is changed):
--   1. saves the current definition of flowmerce.flow_board in fm_backup.view_defs (first copy kept), so
--      shipping_board_evidence_rollback.sql can put it back exactly;
--   2. replaces flowmerce.flow_board with the same 38 columns, same names, types and order. Only how status,
--      last_scan_at, last_scan_place and delivered_at are worked out changes (rules a, b, c above).
-- No table is changed and no row is written, except the one backup row. Flowmerce needs no restart (the board
-- reloads within minutes).
-- Not touched: flowmerce.tracking, status_map and ingest_shopify_orders (the shared import). Fixing (b) at the
-- source, for every app that reads tracking, is the database owner's call: add FULFILLED / MARKED_AS_FULFILLED
-- to status_map as 'pending'.
-- Written 2026-11-30. Undo: shipping_board_evidence_rollback.sql
-- =====================================================================================

begin;

create schema if not exists fm_backup;
revoke all on schema fm_backup from public, anon, authenticated;
create table if not exists fm_backup.view_defs (
  view_name   text primary key,
  definition  text not null,
  reloptions  text[],
  acl         aclitem[],
  owner_name  text not null,
  comment     text,
  triggers    text[] not null default '{}',
  saved_at    timestamptz not null default now()
);
revoke all on fm_backup.view_defs from public, anon, authenticated;

-- the board as it is now (a second run keeps this first copy, not the already-changed view)
insert into fm_backup.view_defs (view_name, definition, reloptions, acl, owner_name, comment)
select 'flowmerce.flow_board before shipping_board_evidence', rtrim(pg_get_viewdef(c.oid, true), E'; \n'),
       c.reloptions, c.relacl, pg_get_userbyid(c.relowner), obj_description(c.oid, 'pg_class')
from pg_class c
where c.oid = 'flowmerce.flow_board'::regclass
on conflict (view_name) do nothing;

-- One row per parcel or open order, the same 38 columns as before (shipping/board.py:103-107).
create or replace view flowmerce.flow_board with (security_invoker = true) as
with ord as (
  select o.id,
         st.code                                                          as store,
         nullif(regexp_replace(o.external_id, '\D', '', 'g'), '')::bigint as shop_id,
         o.name,
         o.src_created_at                                                 as placed_at,
         o.total,
         o.currency::text                                                 as currency,
         o.financial_status,
         o.fulfillment_status,
         o.cancelled_at,
         o.ship_city,
         o.ship_province                                                  as ship_state,
         coalesce(o.note_done, false)                                     as note_done
  from flowmerce.shop_order o
  join flowmerce.store st on st.id = o.store_id
),
last_event as (   -- Shopify's newest tracking event per fulfilment: the board's "last scan" text, time and place
  select distinct on (e.fulfillment_id) e.fulfillment_id, e.message, e.happened_at,
         nullif(concat_ws(', ', nullif(btrim(e.city), ''), nullif(btrim(e.province), '')), '') as place
  from flowmerce.fulfillment_event e
  order by e.fulfillment_id, e.happened_at desc nulls last
),
amz as (          -- the ERP's Amazon (MCF) note per order, newest first
  select distinct on (n.order_id)
         n.order_id,
         nullif(n.mcf_status, '') as amazon_status,
         n.mcf_at                 as amazon_at,
         nullif(n.mcf_id, '')     as amazon_ref,
         n.mcf_trk
  from flowmerce.erp_mcf_notes n
  where nullif(n.mcf_id, '') is not null
  order by n.order_id, n.mcf_at desc nulls last
),
amz_pkg as (      -- one row per tracking number Amazon gave (mcf_trk is a comma-separated list)
  select a.order_id, a.amazon_status, a.amazon_at, a.amazon_ref,
         nullif(btrim(p.trk), '') as amazon_tracking, p.n as pkg_no
  from amz a
  cross join lateral unnest(case when coalesce(a.mcf_trk, '') = '' then array[null::text]
                                 else string_to_array(a.mcf_trk, ',') end) with ordinality as p(trk, n)
)
select 'tracking'::text                                     as row_kind,
       t.tracking_id::text                                  as row_id,
       t.tracking_id,
       t.store,
       o.shop_id                                            as order_id,
       t.order_name,
       t.placed_at,
       t.shipment_id,
       t.kind,
       t.carrier_name,
       t.tracking_number,
       t.track_url,
       -- (a) a fulfilment Shopify marked delivered stays delivered, whatever word Shopify shows later (old rule:
       --     nothing undoes a delivery); a return keeps its own status
       -- (b) Shopify's FULFILLED with no carrier word at all is "no carrier evidence yet" = pending, as in the old
       --     database (the new import reads any word missing from status_map as in_transit)
       case when fd.delivered_at is not null and t.status <> 'returned' then 'delivered'
            when upper(coalesce(t.raw_status, '')) in ('FULFILLED', 'MARKED_AS_FULFILLED')
                 and t.status = 'in_transit' and t.last_scan_at is null and le.fulfillment_id is null then 'pending'
            else t.status end                               as status,
       t.raw_status,
       t.source,
       -- dispatched = the earlier of Shopify's fulfilment and the carrier's pickup (as in the old 108)
       least(t.shipped_at, tk.picked_up_at)                 as shipped_at,
       -- (c) the time and place of Shopify's newest tracking event when the tracking row has none (the new
       --     import never writes last_scan_at), so the board's clock runs from the last scan, not from dispatch
       coalesce(t.last_scan_at, le.happened_at)             as last_scan_at,
       coalesce(t.last_scan_place, le.place)                as last_scan_place,
       coalesce(le.message, tk.exception_text)              as last_scan_text,
       coalesce(t.delivered_at, fd.delivered_at)            as delivered_at,
       t.eta::date                                          as eta,
       t.last_check_ok_at,
       t.team_mark,
       t.team_mark_at,
       t.open_exceptions::integer                           as open_exceptions,
       o.total, o.currency, o.financial_status, o.fulfillment_status, o.cancelled_at,
       o.ship_city, o.ship_state, o.note_done,
       a.amazon_status,
       a.amazon_at,
       a.amazon_ref,
       nullif(btrim(split_part(a.mcf_trk, ',', 1)), '')     as amazon_tracking,
       null::timestamptz                                    as amazon_checked_at
from flowmerce.shipment_list t
join ord o                      on o.id = t.order_id
left join flowmerce.tracking tk on tk.id = t.tracking_id
left join flowmerce.shipment sh on sh.id = t.shipment_id
left join flowmerce.fulfillment fd on fd.id = sh.fulfillment_id
                               and lower(coalesce(fd.status, '')) not in ('cancelled', 'error', 'failure')
left join last_event le         on le.fulfillment_id = sh.fulfillment_id
left join amz a                 on a.order_id = t.order_id

union all

-- A fulfilment with no tracking row of its own. Two orders sent in ONE parcel share one number whose tracking row
-- belongs to only one of them: the other reads that shared parcel's number, status and last scan.
select 'shipment', sh.id::text, null::uuid,
       o.store, o.shop_id, o.name, o.placed_at,
       sh.id, sh.kind,
       coalesce(c.name, nullif(sh.carrier_name_raw, '')), tn.tracking_number, null::text,
       -- the same rules as for tracking rows (a: delivered stays delivered, b: FULFILLED alone is pending)
       case when f.delivered_at is not null and coalesce(tn.status, '') <> 'returned' then 'delivered'
            when upper(coalesce(tn.raw_status, '')) in ('FULFILLED', 'MARKED_AS_FULFILLED')
                 and tn.status = 'in_transit' and tn.last_scan_at is null and le.fulfillment_id is null then 'pending'
            else coalesce(tn.status, 'pending') end,
       tn.raw_status, 'shopify'::text,
       least(coalesce(f.src_created_at, sh.created_at), f.in_transit_at),
       -- (c) Shopify's newest tracking event when the tracking row has no scan time
       coalesce(tn.last_scan_at, le.happened_at), coalesce(tn.last_scan_place, le.place),
       coalesce(le.message, tn.exception_text),
       coalesce(f.delivered_at, tn.delivered_at), coalesce(f.estimated_delivery_at, tn.eta)::date, tn.last_check_ok_at,
       null::text, null::timestamptz,
       0,
       o.total, o.currency, o.financial_status, o.fulfillment_status, o.cancelled_at,
       o.ship_city, o.ship_state, o.note_done,
       a.amazon_status, a.amazon_at, a.amazon_ref, nullif(btrim(split_part(a.mcf_trk, ',', 1)), ''), null::timestamptz
from flowmerce.shipment sh
join ord o                         on o.id = sh.order_id
left join flowmerce.fulfillment f  on f.id = sh.fulfillment_id
left join flowmerce.carrier c      on c.code = sh.carrier_code
left join last_event le            on le.fulfillment_id = sh.fulfillment_id
left join amz a                    on a.order_id = sh.order_id
left join lateral (
  select t2.tracking_number, t2.status, t2.raw_status, t2.last_scan_at, t2.last_scan_place,
         t2.delivered_at, t2.eta, t2.last_check_ok_at, t2.exception_text
  from flowmerce.tracking t2
  where t2.store_id = sh.store_id
    and t2.carrier_code = sh.carrier_code
    and t2.tracking_number = any(f.tracking_numbers)
  order by (t2.status = 'delivered') desc, t2.updated_at desc nulls last
  limit 1
) tn on true
where coalesce(sh.step, '') <> 'cancelled'
  and not exists (select 1 from flowmerce.tracking t where t.shipment_id = sh.id)

union all

-- Shopify: unfulfilled, no fulfilment. ERP: has an Amazon (MCF) order -> one row per Amazon tracking number.
select 'amazon', coalesce(o.shop_id::text, o.id::text) || ':' || az.pkg_no::text, null::uuid,
       o.store, o.shop_id, o.name, o.placed_at,
       null::uuid, 'mcf'::text,
       case when az.amazon_tracking ~* '^TBA'               then 'Amazon Logistics US'
            when az.amazon_tracking ~ '^(9[2-5]\d{18,24})$' then 'USPS'
            when az.amazon_tracking ~* '^1Z'                then 'UPS'
            when az.amazon_tracking is not null             then 'Amazon (carrier not named)'
            else 'Amazon Logistics US' end,
       az.amazon_tracking,
       case when az.amazon_tracking ~* '^TBA'               then 'https://track.amazon.com/tracking/' || az.amazon_tracking
            when az.amazon_tracking ~ '^(9[2-5]\d{18,24})$' then 'https://tools.usps.com/go/TrackConfirmAction?tLabels=' || az.amazon_tracking
            when az.amazon_tracking ~* '^1Z'                then 'https://www.ups.com/track?tracknum=' || az.amazon_tracking end,
       'pending'::text, az.amazon_status, 'amazon'::text,
       -- the ERP's MCF words are Planning / Processing / Complete; Complete means Amazon has shipped it
       case when az.amazon_status ~* 'shipped|complete' then az.amazon_at end, null::timestamptz, null::text,
       'Amazon: ' || coalesce(az.amazon_status, 'request sent, no answer yet'),
       null::timestamptz, null::date, null::timestamptz,
       null::text, null::timestamptz,
       0,
       o.total, o.currency, o.financial_status, o.fulfillment_status, o.cancelled_at,
       o.ship_city, o.ship_state, o.note_done,
       az.amazon_status, az.amazon_at, az.amazon_ref, az.amazon_tracking, null::timestamptz
from ord o
join amz_pkg az on az.order_id = o.id
where o.placed_at > now() - interval '60 days'
  and o.cancelled_at is null
  and coalesce(o.fulfillment_status, '') not in ('FULFILLED', 'FULFILLMENT_NOT_REQUIRED')
  and not exists (select 1 from flowmerce.shipment sh where sh.order_id = o.id)

union all

-- Not dispatched yet: recent, open, unfulfilled, no fulfilment and no Amazon order.
select 'order', coalesce(o.shop_id::text, o.id::text), null::uuid,
       o.store, o.shop_id, o.name, o.placed_at,
       null::uuid, null::text,
       null::text, null::text, null::text,
       null::text, null::text, null::text,
       null::timestamptz, null::timestamptz, null::text, null::text,
       null::timestamptz, null::date, null::timestamptz,
       null::text, null::timestamptz,
       0,
       o.total, o.currency, o.financial_status, o.fulfillment_status, o.cancelled_at,
       o.ship_city, o.ship_state, o.note_done,
       null::text, null::timestamptz, null::text, null::text, null::timestamptz
from ord o
where o.placed_at > now() - interval '60 days'
  and o.cancelled_at is null
  and coalesce(o.fulfillment_status, '') not in ('FULFILLED', 'FULFILLMENT_NOT_REQUIRED')
  and not exists (select 1 from flowmerce.shipment sh where sh.order_id = o.id)
  and not exists (select 1 from amz where amz.order_id = o.id);

comment on view flowmerce.flow_board is
  'Flowmerce Shipping board: one row per parcel or open order (old ops.flow_board, rebuilt on the new tables). Read-only.';
revoke all on flowmerce.flow_board from public, anon, authenticated;
grant select on flowmerce.flow_board to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what the board reads now
select count(*) filter (where row_kind in ('tracking', 'shipment') and status = 'pending'
                          and upper(coalesce(raw_status, '')) in ('FULFILLED', 'MARKED_AS_FULFILLED'))
         as "label only, now pending",
       count(*) filter (where row_kind in ('tracking', 'shipment') and last_scan_at is not null)
         as "with a last scan time",
       count(*) filter (where row_kind in ('tracking', 'shipment') and status = 'delivered') as "delivered",
       (select saved_at from fm_backup.view_defs
         where view_name = 'flowmerce.flow_board before shipping_board_evidence') as "backup of the old view"
from flowmerce.flow_board;
