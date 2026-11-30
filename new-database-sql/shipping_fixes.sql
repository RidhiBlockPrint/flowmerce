-- =====================================================================================
-- Flowmerce · new database · Shipping fixes
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. flowmerce.tracking_scans  + column province      (the scan table calls it `state`)
--   2. flowmerce.sync_runs       + columns cursor and rows_failed
--                                (cursor = sync_run.cursor_after; rows_failed = a new, empty column on sync_run)
--   3. flowmerce.flow_board      NEW read-only view: the main Shipping board, built from the new tables
--
-- Before changing anything it saves the current definitions of the two views (schema fm_backup, which the
-- API does not show), so shipping_fixes_rollback.sql can put them back exactly as they were.
--
-- Steps 1 and 2 read each view's current definition and only ADD columns at the end, so nothing that reads
-- those views today changes. If a view is not the simple shape expected, the step stops with an error and
-- the whole run changes nothing.
--
-- No data is read into or written to any table, except that step 2 adds one empty column (sync_run.rows_failed).
--
-- After running: set SHIPPING_SCHEMA=flowmerce in Flowmerce/.env and restart Flowmerce.
-- Written 2026-11-27 from the new database's API description, without SQL access: NOT yet run anywhere.
-- The last statement prints a short report of what each step did.
-- =====================================================================================

begin;

create temp table if not exists fm_report (n serial, step text, result text);

-- ---------------------------------------------------------------- backup of the two views (first copy kept)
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

insert into fm_backup.view_defs (view_name, definition, reloptions, acl, owner_name, comment, triggers)
select c.oid::regclass::text,
       rtrim(pg_get_viewdef(c.oid, true), E'; \n'),
       c.reloptions,
       c.relacl,
       pg_get_userbyid(c.relowner),
       obj_description(c.oid, 'pg_class'),
       array(select pg_get_triggerdef(t.oid) from pg_trigger t where t.tgrelid = c.oid and not t.tgisinternal)
from pg_class c
where c.oid in ('flowmerce.tracking_scans'::regclass, 'flowmerce.sync_runs'::regclass)
on conflict (view_name) do nothing;   -- a second run keeps the original copy, not the already-changed one

insert into fm_report (step, result)
select '0 backup', string_agg(view_name || ' saved ' || to_char(saved_at, 'YYYY-MM-DD HH24:MI'), '; ')
from fm_backup.view_defs;

-- ---------------------------------------------------------------- helper (exists only during this run)
-- Appends columns to the end of a plain one-SELECT view and keeps its options, grants, owner and triggers.
-- p_anchor: a column the view already reads, used to find the right table alias; '$' in p_cols becomes that alias.
create or replace function pg_temp.fm_add_view_columns(p_view regclass, p_anchor text, p_cols text)
returns text language plpgsql as $fn$
declare
  def   text := rtrim(pg_get_viewdef(p_view, true), E'; \n');
  pos   int;
  alias text;
  opts  text;
  cols  text;
begin
  pos := strpos(def, E'\n   FROM ');               -- where the top-level column list ends (pretty-printed form)
  if def !~* '^\s*select\s' or def ~* '\m(union|intersect|except)\M' or pos = 0 then
    raise exception '% is not a single plain SELECT, so it was not changed. Run  select pg_get_viewdef(''%'', true);  and send the result.',
      p_view, p_view;
  end if;
  alias := substring(left(def, pos) from '([A-Za-z_][A-Za-z0-9_]*)\.' || p_anchor || '\M');
  if alias is null then
    raise exception 'Could not tell which table gives %.%, so it was not changed.', p_view, p_anchor;
  end if;
  select coalesce(' with (' || array_to_string(reloptions, ', ') || ')', '') into opts from pg_class where oid = p_view;
  cols := replace(p_cols, '$', alias);
  execute format('create or replace view %s%s as %s', p_view, opts,
                 left(def, pos - 1) || ',' || E'\n    ' || cols || substr(def, pos));
  return 'added: ' || cols;
end
$fn$;

-- ---------------------------------------------------------------- 1. tracking_scans.province
-- The Shipping board asks for province (shipping/board.py:1365); without it the scan history request fails.
do $$
begin
  if exists (select 1 from information_schema.columns
             where table_schema = 'flowmerce' and table_name = 'tracking_scans' and column_name = 'province') then
    insert into fm_report (step, result) values ('1 tracking_scans', 'province already there, nothing to do');
  else
    insert into fm_report (step, result)
    values ('1 tracking_scans', pg_temp.fm_add_view_columns('flowmerce.tracking_scans', 'city', '$.state AS province'));
  end if;
end
$$;

-- ---------------------------------------------------------------- 2. sync_runs.cursor and rows_failed
-- Read by shipping/shopify_source.py:230 and mcf_sync.py:107 (cursor) and written by the Shopify poll, the
-- Amazon import and the FedEx check (cursor, rows_failed: fedex.py:501).
do $$
declare
  trg text;
begin
  if not exists (select 1 from pg_depend d join pg_rewrite r on r.oid = d.objid
                 where r.ev_class = 'flowmerce.sync_runs'::regclass and d.refobjid = 'flowmerce.sync_run'::regclass) then
    raise exception 'flowmerce.sync_runs does not read flowmerce.sync_run, so it was not changed. Send  select pg_get_viewdef(''flowmerce.sync_runs'', true);';
  end if;

  alter table flowmerce.sync_run add column if not exists rows_failed integer;

  if exists (select 1 from information_schema.columns
             where table_schema = 'flowmerce' and table_name = 'sync_runs' and column_name = 'cursor') then
    insert into fm_report (step, result) values ('2 sync_runs', 'cursor already there, nothing to do');
  else
    insert into fm_report (step, result)
    values ('2 sync_runs', pg_temp.fm_add_view_columns('flowmerce.sync_runs', 'started_at',
                                                        '$.cursor_after AS cursor, $.rows_failed'));
  end if;

  select string_agg(format('%s → %s', t.tgname, t.tgfoid::regprocedure), ', ') into trg
  from pg_trigger t where t.tgrelid = 'flowmerce.sync_runs'::regclass and not t.tgisinternal;
  insert into fm_report (step, result) values ('2 sync_runs writes',
    case when trg is null
         then 'no triggers: writes go straight to sync_run, so cursor and rows_failed are saved'
         else 'ACTION NEEDED: trigger(s) ' || trg || ' write this view. They must also copy NEW.cursor into '
              || 'sync_run.cursor_after and NEW.rows_failed into sync_run.rows_failed, or those two are not saved'
    end);
end
$$;

-- ---------------------------------------------------------------- 3. flow_board (the main Shipping board)
-- One row per parcel or open order, the same 38 columns the old ops.flow_board had (shipping/board.py:103-107).
-- Four kinds of row:
--   tracking  every tracking number (flowmerce.shipment_list), delivered ones included
--   shipment  a fulfilment with no tracking row of its own (reads a shared parcel's number when there is one)
--   amazon    an order Shopify shows unfulfilled, with no fulfilment, but with an Amazon (MCF) order in the ERP
--   order     an order from the last 60 days, not cancelled, not fulfilled, no fulfilment, no Amazon order
-- order_id is Shopify's numeric order id (taken from shop_order.external_id), because the board keys orders by it.
-- Amazon columns come from flowmerce.erp_mcf_notes (the ERP's MCF notes); the old view read the hub's own checks.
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
last_event as (   -- Shopify's newest tracking event per fulfilment: the board's "last scan" text
  select distinct on (e.fulfillment_id) e.fulfillment_id, e.message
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
       t.status,
       t.raw_status,
       t.source,
       -- dispatched = the earlier of Shopify's fulfilment and the carrier's pickup (as in the old 108)
       least(t.shipped_at, tk.picked_up_at)                 as shipped_at,
       t.last_scan_at,
       t.last_scan_place,
       coalesce(le.message, tk.exception_text)              as last_scan_text,
       t.delivered_at,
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
left join last_event le         on le.fulfillment_id = sh.fulfillment_id
left join amz a                 on a.order_id = t.order_id

union all

-- A fulfilment with no tracking row of its own. Two orders sent in ONE parcel share one number whose tracking row
-- belongs to only one of them: the other reads that shared parcel's number, status and last scan.
select 'shipment', sh.id::text, null::uuid,
       o.store, o.shop_id, o.name, o.placed_at,
       sh.id, sh.kind,
       coalesce(c.name, nullif(sh.carrier_name_raw, '')), tn.tracking_number, null::text,
       coalesce(tn.status, 'pending'), tn.raw_status, 'shopify'::text,
       least(coalesce(f.src_created_at, sh.created_at), f.in_transit_at),
       tn.last_scan_at, tn.last_scan_place, coalesce(le.message, tn.exception_text),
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

insert into fm_report (step, result)
select '3 flow_board', format('%s rows: %s tracking, %s shipment, %s amazon, %s order',
         count(*), count(*) filter (where row_kind = 'tracking'), count(*) filter (where row_kind = 'shipment'),
         count(*) filter (where row_kind = 'amazon'), count(*) filter (where row_kind = 'order'))
from flowmerce.flow_board;

notify pgrst, 'reload schema';   -- the API sees the new view and columns straight away

commit;

select step, result from fm_report order by n;
