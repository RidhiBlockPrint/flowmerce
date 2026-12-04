-- =====================================================================================
-- Flowmerce · new database · Shipping: DHL tracking (owner, 4 Dec 2026: Flowmerce fills DHL itself)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. dhl_tracking  NEW table: DHL's answer per tracking number (DHL Shipment Tracking - Unified API),
--                    written only by Flowmerce's DHL check (shipping/dhl.py). Same columns as fedex_tracking.
--   2. a test: can Flowmerce log its DHL checks (flowmerce.sync_runs, source dhl)? The test row is always rolled back.
--
-- Changes no existing data. The last statement prints a short report.
-- After running it, add "dhl" to NEW_DB_FLOWMERCE_FILLS (e.g. NEW_DB_FLOWMERCE_FILLS=ads,dhl) where the check runs.
-- Undo: dhl_tracking_rollback.sql
-- =====================================================================================

begin;

create temp table if not exists fm_dhl_report (n serial, step text, result text);
truncate fm_dhl_report;

-- ---------------------------------------------------------------- 1. dhl_tracking
-- One row per tracking number (upsert on tracking_number). Only statuses, times, city / country and DHL's own event
-- wording: never who signed, an address or a signature.
create table if not exists flowmerce.dhl_tracking (
  tracking_number     text primary key,
  found               boolean not null default true,            -- false: DHL does not know the number
  status              text,                                      -- Flowmerce's word: delivered, in_transit, exception, ...
  code                text,                                      -- DHL's status code (pre-transit, transit, delivered, failure, unknown)
  status_text         text,                                      -- DHL's status wording
  service             text,                                      -- DHL service, e.g. express
  label_at            timestamptz,                               -- label / shipment data received
  received_at         timestamptz,                               -- DHL had it (first real scan)
  received_place      text,                                      -- where DHL first had it: city, country
  delivered_at        timestamptz,
  eta                 date,
  last_event_at       timestamptz,
  last_event_text     text,
  last_event_city     text,
  last_event_state    text,
  last_event_country  text,
  exception_text      text,
  events              jsonb not null default '[]'::jsonb,       -- DHL's scans: at, code, text, city, state, country
  checked_at          timestamptz not null default now()        -- when DHL was last asked
);
comment on table flowmerce.dhl_tracking is
  'Flowmerce: DHL Shipment Tracking (Unified) answer per tracking number (shipping/dhl.py). Written only by Flowmerce. No names, addresses or signatures.';
alter table flowmerce.dhl_tracking enable row level security;
revoke all on flowmerce.dhl_tracking from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.dhl_tracking to service_role;

insert into fm_dhl_report (step, result)
select '1 dhl_tracking', format('table ready, %s rows (fills on "Check DHL now" and the 2-hourly check)', count(*))
from flowmerce.dhl_tracking;

-- ---------------------------------------------------------------- 2. can Flowmerce log its DHL checks?
do $$
declare
  msg text;
begin
  begin
    insert into flowmerce.sync_runs (source, kind, triggered_by)
    values ('dhl', 'poll', 'dhl_tracking.sql test (rolled back)');
    raise exception 'fm_test_ok';
  exception when others then
    msg := sqlerrm;
  end;
  insert into fm_dhl_report (step, result) values ('2 run log test',
    case when msg = 'fm_test_ok' then 'Flowmerce can log its DHL checks (test row rolled back)'
         else 'Flowmerce cannot log its DHL checks: ' || msg
    end);
end
$$;

notify pgrst, 'reload schema';

commit;

select step, result from fm_dhl_report order by n;
