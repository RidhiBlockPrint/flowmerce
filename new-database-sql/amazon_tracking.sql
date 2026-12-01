-- =====================================================================================
-- Flowmerce · new database · Amazon (MCF) tracking on the Shipping board
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
-- Needs shipping_fixes.sql to have been run first.
--
-- The team's Sellora tool writes Amazon's MCF tracking into the "Sellora MCF Tracking" Google Sheet every morning.
-- Flowmerce copies that sheet into flowmerce.mcf_sheet_row (the new database's table for exactly this: "Amazon MCF,
-- sheet now, API later"), and the Shipping board reads it through the view below, so Amazon's DELIVERED reaches
-- the board.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. flowmerce.mcf_sheet_row  + unique key (store_id, mcf_id, parcel)   only if no such key exists yet
--                                (the key the schema review asked for; the copy updates rows instead of duplicating)
--   2. flowmerce.mcf_sheet_row  + column last_scan_at (timestamptz, empty)  the time of Amazon's last scan
--   3. flowmerce.amazon_mcf_packages  NEW read-only view: mcf_sheet_row in the shape the board's Amazon code reads
--   4. a test: can Flowmerce write its run log (flowmerce.sync_runs)? The test row is always rolled back.
--
-- No data is changed. The last statement prints a short report.
-- Written 2026-11-27 from the API description, without SQL access: NOT yet run anywhere.
-- Undo: amazon_tracking_rollback.sql
-- =====================================================================================

begin;

create temp table if not exists fm_amazon_report (n serial, step text, result text);
truncate fm_amazon_report;

-- ---------------------------------------------------------------- 1. unique key
do $$
begin
  if exists (
    select 1
    from pg_index i
    where i.indrelid = 'flowmerce.mcf_sheet_row'::regclass
      and i.indisunique and i.indpred is null and i.indexprs is null and i.indnkeyatts = 3
      and (select array_agg(a.attname::text order by a.attname)
             from pg_attribute a
            where a.attrelid = i.indrelid and a.attnum = any (i.indkey)) = array['mcf_id', 'parcel', 'store_id']
  ) then
    insert into fm_amazon_report (step, result) values ('1 unique key', 'already there, nothing to do');
  else
    if exists (select 1 from flowmerce.mcf_sheet_row group by store_id, mcf_id, parcel having count(*) > 1) then
      raise exception 'mcf_sheet_row already holds repeated store + MCF id + parcel rows, so no key was added. Nothing was changed.';
    end if;
    create unique index mcf_sheet_row_store_mcf_parcel_key
      on flowmerce.mcf_sheet_row (store_id, mcf_id, parcel) nulls not distinct;
    insert into fm_amazon_report (step, result) values ('1 unique key', 'added mcf_sheet_row_store_mcf_parcel_key (store_id, mcf_id, parcel)');
  end if;
end
$$;

-- ---------------------------------------------------------------- 2. last_scan_at
alter table flowmerce.mcf_sheet_row add column if not exists last_scan_at timestamptz;
comment on column flowmerce.mcf_sheet_row.last_scan_at is 'When Amazon''s last scan happened (from the MCF sheet). Added for the Flowmerce Shipping board.';
insert into fm_amazon_report (step, result) values ('2 last_scan_at', 'column present');

-- ---------------------------------------------------------------- 3. amazon_mcf_packages
-- One row per MCF order + parcel, the columns shipping/amazon_mcf.py reads (COLUMNS + source, synced_at).
-- A "not packed yet" row of an MCF order that has since got its parcel(s) is history, not a parcel: left out.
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

comment on view flowmerce.amazon_mcf_packages is
  'Amazon MCF parcels for the Flowmerce Shipping board, from the MCF sheet copy (mcf_sheet_row). Read-only.';
revoke all on flowmerce.amazon_mcf_packages from public, anon, authenticated;
grant select on flowmerce.amazon_mcf_packages to service_role;

insert into fm_amazon_report (step, result)
select '3 amazon_mcf_packages', format('view ready, %s rows now (fills after Flowmerce copies the sheet)', count(*))
from flowmerce.amazon_mcf_packages;

-- ---------------------------------------------------------------- 4. can Flowmerce log its copy runs?
-- Flowmerce writes one sync_runs row per copy (source amazon, kind import). This tries the same insert and always
-- rolls it back, so nothing is kept either way.
do $$
declare
  msg text;
begin
  begin
    insert into flowmerce.sync_runs (source, kind, triggered_by)
    values ('amazon', 'import', 'amazon_tracking.sql test (rolled back)');
    raise exception 'fm_test_ok';
  exception when others then
    msg := sqlerrm;
  end;
  insert into fm_amazon_report (step, result) values ('4 run log test',
    case when msg = 'fm_test_ok' then 'Flowmerce can log its copy runs (test row rolled back)'
         else 'Flowmerce cannot log its copy runs: ' || msg || '. The copy still works; it just keeps no run history.'
    end);
end
$$;

notify pgrst, 'reload schema';

commit;

select step, result from fm_amazon_report order by n;
