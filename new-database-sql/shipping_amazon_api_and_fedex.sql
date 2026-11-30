-- =====================================================================================
-- Flowmerce · new database · Shipping: Amazon MCF straight from Amazon, and FedEx tracking
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Needs shipping_fixes.sql, amazon_tracking.sql and run_log_updates.sql to have been run first.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. mcf_package  + 6 columns for Amazon's tracking answer per parcel (empty until something fills them):
--                     tracking_status, delivered_at, last_scan_at, last_scan_text, last_scan_place, checked_at
--   2. amazon_mcf_packages (the view the Shipping board reads) now reads mcf_order / mcf_package FIRST and the
--      sheet copy (mcf_sheet_row) only for MCF orders that are not in mcf_order. Today mcf_order is empty, so the
--      board keeps showing exactly what it shows now; the day Amazon's answers are written to mcf_order /
--      mcf_package, they take over from the sheet with no Flowmerce change.
--   3. fedex_tracking  NEW table: FedEx's answer per tracking number, for "Check FedEx now" (shipping/fedex.py).
--
-- Changes no existing data. The last statement prints a short report.
-- Written 2026-11-27 from the API description, without SQL access: NOT yet run anywhere.
-- Undo: shipping_amazon_api_and_fedex_rollback.sql
-- =====================================================================================

begin;

create temp table if not exists fm_more_report (n serial, step text, result text);
truncate fm_more_report;

-- ---------------------------------------------------------------- 1. mcf_package: Amazon's tracking answer
alter table flowmerce.mcf_package
  add column if not exists tracking_status text,
  add column if not exists delivered_at    timestamptz,
  add column if not exists last_scan_at    timestamptz,
  add column if not exists last_scan_text  text,
  add column if not exists last_scan_place text,
  add column if not exists checked_at      timestamptz;

comment on column flowmerce.mcf_package.tracking_status is 'Amazon''s package status (getPackageTrackingDetails currentStatus): DELIVERED, IN_TRANSIT, OUT_FOR_DELIVERY, DELAYED, UNDELIVERABLE, RETURNING, ...';
comment on column flowmerce.mcf_package.delivered_at    is 'When Amazon says the parcel was delivered.';
comment on column flowmerce.mcf_package.last_scan_at    is 'Time of Amazon''s latest tracking event.';
comment on column flowmerce.mcf_package.last_scan_text  is 'Amazon''s wording for that event.';
comment on column flowmerce.mcf_package.last_scan_place is 'City, state of that event. Never a street address.';
comment on column flowmerce.mcf_package.checked_at      is 'When Amazon was last asked about this parcel.';

insert into fm_more_report (step, result) values ('1 mcf_package', '6 tracking columns present');

-- ---------------------------------------------------------------- 2. amazon_mcf_packages: Amazon first, sheet second
-- Same 25 columns in the same order as before (so nothing that reads it changes).
create or replace view flowmerce.amazon_mcf_packages with (security_invoker = true) as
-- from Amazon (mcf_order / mcf_package): one row per parcel, or one "not shipped yet" row per MCF order
select o.seller_fulfillment_order_id                                as sfo_id,
       st.code                                                      as store,
       so.order_number::text                                        as displayable_order_id,
       o.status                                                     as order_status,
       o.received_at,
       o.status_updated_at                                          as order_status_at,
       coalesce((select jsonb_agg(jsonb_build_object('sku', i.seller_sku, 'qty', i.quantity))
                   from flowmerce.mcf_item i where i.mcf_order_id = o.id), '[]'::jsonb) as items,
       p.amazon_shipment_id,
       case when p.shipped_at is not null or p.tracking_number is not null then 'SHIPPED' end as shipment_status,
       p.shipped_at,
       p.package_number::text                                       as package_number,
       p.tracking_number,
       p.carrier_code,
       p.estimated_arrival_at                                       as estimated_arrival,
       p.tracking_status,
       p.last_scan_text                                             as tracking_status_text,
       p.delivered_at,
       p.last_scan_at                                               as last_event_at,
       p.last_scan_text                                             as last_event_text,
       nullif(btrim(split_part(p.last_scan_place, ',', 1)), '')     as last_event_city,
       nullif(btrim(split_part(p.last_scan_place, ',', 2)), '')     as last_event_state,
       '[]'::jsonb                                                  as events,
       p.checked_at                                                 as fetched_at,
       'amazon_api'::text                                           as source,
       o.synced_at                                                  as synced_at
from flowmerce.mcf_order o
join flowmerce.store st              on st.id = o.store_id
left join flowmerce.shop_order so    on so.id = o.order_id
left join flowmerce.mcf_package p    on p.mcf_order_id = o.id

union all

-- from the MCF sheet copy, for MCF orders Amazon's own data does not have yet
select s.mcf_id                                                     as sfo_id,
       st.code                                                      as store,
       nullif(s.order_number, '')                                   as displayable_order_id,
       s.order_status,
       s.received_at,
       null::timestamptz                                            as order_status_at,
       '[]'::jsonb                                                  as items,
       null::text                                                   as amazon_shipment_id,
       case when s.tracking is not null or s.shipped_at is not null then 'SHIPPED' end as shipment_status,
       s.shipped_at,
       nullif(s.parcel, '')                                         as package_number,
       s.tracking                                                   as tracking_number,
       s.carrier                                                    as carrier_code,
       (s.arrives_by::timestamp at time zone 'UTC')                 as estimated_arrival,
       s.current_status                                             as tracking_status,
       s.last_scan                                                  as tracking_status_text,
       s.delivered_at,
       s.last_scan_at                                               as last_event_at,
       s.last_scan                                                  as last_event_text,
       nullif(btrim(split_part(s.last_scan_where, ',', 1)), '')     as last_event_city,
       nullif(btrim(split_part(s.last_scan_where, ',', 2)), '')     as last_event_state,
       '[]'::jsonb                                                  as events,
       case when s.checked ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}' then s.checked::timestamptz end as fetched_at,
       'sheet'::text                                                as source,
       s.imported_at                                                as synced_at
from flowmerce.mcf_sheet_row s
join flowmerce.store st on st.id = s.store_id
where nullif(s.mcf_id, '') is not null
  and not exists (select 1 from flowmerce.mcf_order m
                  where m.store_id = s.store_id and m.seller_fulfillment_order_id = s.mcf_id)
  and not (coalesce(s.parcel, '') = ''
           and exists (select 1 from flowmerce.mcf_sheet_row x
                       where x.store_id = s.store_id and x.mcf_id = s.mcf_id and coalesce(x.parcel, '') <> ''));

comment on view flowmerce.amazon_mcf_packages is
  'Amazon MCF parcels for the Flowmerce Shipping board: Amazon''s own data (mcf_order / mcf_package) first, the MCF sheet copy (mcf_sheet_row) for the rest. Read-only.';
revoke all on flowmerce.amazon_mcf_packages from public, anon, authenticated;
grant select on flowmerce.amazon_mcf_packages to service_role;

insert into fm_more_report (step, result)
select '2 amazon_mcf_packages',
       format('%s rows: %s from Amazon''s own data, %s from the sheet copy',
              count(*), count(*) filter (where source = 'amazon_api'), count(*) filter (where source = 'sheet'))
from flowmerce.amazon_mcf_packages;

-- ---------------------------------------------------------------- 3. fedex_tracking
-- One row per tracking number, written by Flowmerce's FedEx check (upsert on tracking_number). Only statuses, times,
-- city / state / country and FedEx's own event wording: never who signed, an address or a signature.
create table if not exists flowmerce.fedex_tracking (
  tracking_number     text primary key,
  found               boolean not null default true,            -- false: FedEx does not know the number
  status              text,                                      -- Flowmerce's word: delivered, in_transit, exception, ...
  code                text,                                      -- FedEx's status code (DL, IT, OD, DE, ...)
  status_text         text,                                      -- FedEx's status wording
  service             text,                                      -- FedEx service, e.g. FedEx International Priority
  label_at            timestamptz,                               -- label created
  received_at         timestamptz,                               -- FedEx had it (pickup, tender or first real scan)
  received_place      text,                                      -- where FedEx first had it: city, state, country
  delivered_at        timestamptz,
  eta                 date,
  last_event_at       timestamptz,
  last_event_text     text,
  last_event_city     text,
  last_event_state    text,
  last_event_country  text,
  exception_text      text,
  events              jsonb not null default '[]'::jsonb,       -- FedEx's scans: at, code, text, city, state, country
  checked_at          timestamptz not null default now()        -- when FedEx was last asked
);
comment on table flowmerce.fedex_tracking is
  'Flowmerce: FedEx Track API answer per tracking number (shipping/fedex.py). No names, addresses or signatures.';
alter table flowmerce.fedex_tracking enable row level security;
revoke all on flowmerce.fedex_tracking from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.fedex_tracking to service_role;

insert into fm_more_report (step, result)
select '3 fedex_tracking', format('table ready, %s rows (fills on "Check FedEx now")', count(*))
from flowmerce.fedex_tracking;

notify pgrst, 'reload schema';

commit;

select step, result from fm_more_report order by n;
