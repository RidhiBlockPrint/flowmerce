-- =====================================================================================
-- Flowmerce · new database · UNDO shipping_amazon_api_and_fedex.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
--   * amazon_mcf_packages goes back to reading only the sheet copy (as amazon_tracking.sql made it)
--   * drops the 6 tracking columns from mcf_package       (any Amazon answers stored in them are LOST)
--   * drops the table fedex_tracking                      (every saved FedEx answer is LOST)
-- =====================================================================================

begin;

create or replace view flowmerce.amazon_mcf_packages with (security_invoker = true) as
select s.mcf_id                                                      as sfo_id,
       st.code                                                       as store,
       nullif(s.order_number, '')                                    as displayable_order_id,
       s.order_status,
       s.received_at,
       null::timestamptz                                             as order_status_at,
       '[]'::jsonb                                                   as items,
       null::text                                                    as amazon_shipment_id,
       case when s.tracking is not null or s.shipped_at is not null then 'SHIPPED' end as shipment_status,
       s.shipped_at,
       nullif(s.parcel, '')                                          as package_number,
       s.tracking                                                    as tracking_number,
       s.carrier                                                     as carrier_code,
       (s.arrives_by::timestamp at time zone 'UTC')                  as estimated_arrival,
       s.current_status                                              as tracking_status,
       s.last_scan                                                   as tracking_status_text,
       s.delivered_at,
       s.last_scan_at                                                as last_event_at,
       s.last_scan                                                   as last_event_text,
       nullif(btrim(split_part(s.last_scan_where, ',', 1)), '')      as last_event_city,
       nullif(btrim(split_part(s.last_scan_where, ',', 2)), '')      as last_event_state,
       '[]'::jsonb                                                   as events,
       case when s.checked ~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}' then s.checked::timestamptz end as fetched_at,
       'sheet'::text                                                 as source,
       s.imported_at                                                 as synced_at
from flowmerce.mcf_sheet_row s
join flowmerce.store st on st.id = s.store_id
where nullif(s.mcf_id, '') is not null
  and not (coalesce(s.parcel, '') = ''
           and exists (select 1 from flowmerce.mcf_sheet_row x
                       where x.store_id = s.store_id and x.mcf_id = s.mcf_id and coalesce(x.parcel, '') <> ''));

alter table flowmerce.mcf_package
  drop column if exists tracking_status,
  drop column if exists delivered_at,
  drop column if exists last_scan_at,
  drop column if exists last_scan_text,
  drop column if exists last_scan_place,
  drop column if exists checked_at;

drop table if exists flowmerce.fedex_tracking;

notify pgrst, 'reload schema';

commit;

select 'Amazon API columns and FedEx table removed; the board reads the sheet copy only' as result;
