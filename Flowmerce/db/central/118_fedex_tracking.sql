-- =====================================================================================
-- Flowmerce central database · 118 · FedEx's own tracking answers (FedEx Track API)
-- Safe to run more than once. Adds one table to schema `ops`; changes no existing table and never
-- writes public.*.
--
-- The Flowmerce backend (src/flowmerce/modules/shipping/fedex.py) asks FedEx every hour about every
-- open FedEx parcel on the Shipping board and saves FedEx's answer here, one row per tracking
-- number (insert ... on conflict (tracking_number) do update). Each check is logged in
-- ops.sync_runs with source 'fedex', kind 'poll' (both already allowed by 040), so the page can say
-- when FedEx was last checked. The Shipping board lays these answers over Shopify's data for FedEx
-- parcels: FedEx's word wins, and nothing undoes a delivery.
--
-- "received_at" is FedEx's acknowledgement: when FedEx received the parcel (pickup / tender time,
-- or its first scan after "label created"). Empty while FedEx only has the label.
--
-- No personal data: no recipient or signer name, no address, no signature. Places are city, state
-- and country only. Secrets: the FedEx keys stay in the server's .env; nothing secret is stored here.
-- =====================================================================================

create table if not exists ops.fedex_tracking (
  tracking_number     text primary key,                 -- letters and digits only, upper case
  found               boolean not null,                 -- false: FedEx does not know this number
  status              text not null default 'pending' check (status in (
                        'pending','info_received','in_transit','out_for_delivery','delivered',
                        'exception','returned')),       -- FedEx's status in the board's words
  code                text,                             -- FedEx's status code: OC/IN label created,
                                                        -- PU picked up, IT, OD, DL, DE, SE, RS, CA ...
  status_text         text,                             -- FedEx's words for it ("Label created")
  service             text,                             -- "FedEx International Priority" ...
  label_at            timestamptz,                      -- FedEx got the shipment information
  received_at         timestamptz,                      -- FedEx received the parcel (acknowledged)
  received_place      text,                             -- where: "Jaipur, RJ, IN"
  delivered_at        timestamptz,
  eta                 date,                             -- FedEx's estimated delivery date
  last_event_at       timestamptz,                      -- FedEx's newest physical scan
  last_event_text     text,
  last_event_city     text,
  last_event_state    text,
  last_event_country  text,
  exception_text      text,                             -- why, for an exception or a return
  events              jsonb not null default '[]',      -- newest first, at most 30:
                                                        -- {at, code, text, city, state, country}
  checked_at          timestamptz not null default now(),   -- when FedEx gave this answer
  -- delivered must come with a time; a parcel is never "delivered" without one
  check (status <> 'delivered' or delivered_at is not null)
);
create index if not exists fedex_tracking_checked on ops.fedex_tracking (checked_at desc);
comment on table ops.fedex_tracking is 'FedEx Track API answers, one row per tracking number. Written by the Flowmerce backend (shipping/fedex.py); read by the Shipping board.';
comment on column ops.fedex_tracking.received_at is 'FedEx acknowledgement: when FedEx received the parcel. Null while FedEx only has the label.';

-- ---------------------------------------------------------------- security (as 080: service role only)
alter table ops.fedex_tracking enable row level security;
revoke all on ops.fedex_tracking from public, anon, authenticated;
grant select, insert, update, delete on ops.fedex_tracking to service_role;
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'flowmerce_app') then
    execute 'grant select, insert, update, delete on ops.fedex_tracking to flowmerce_app';
  end if;
end $$;

-- ---------------------------------------------------------------- bookkeeping
insert into ops.schema_migrations (file, note)
values ('118_fedex_tracking.sql', 'ops.fedex_tracking: FedEx Track API answers per tracking number')
on conflict (file) do update set applied_at = now();

notify pgrst, 'reload schema';
