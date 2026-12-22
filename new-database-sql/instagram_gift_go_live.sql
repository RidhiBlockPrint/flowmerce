-- =====================================================================================
-- Flowmerce · new database · Instagram, gift orders sent to Amazon (part 1 of the go-live)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (plan approved: Flowmerce/docs/plans/instagram-gift-go-live.md). Needs instagram_gift_orders.sql
-- first. Changes no existing row (test gift orders stay as they are):
--   ig_gift_order   may now also hold real orders (mode 'live') with their states, what Amazon quoted, who sent it, and
--                   whether Flowmerce filled the round's Gift sent date. Every new column is optional.
--   ig_gift_held    NEW: while a gift is being sent, its delivery address and packing-slip note, ENCRYPTED by the server
--                   (GIFT_ADDRESS_KEY, kept only in the server's .env). The row is deleted when Amazon has the order,
--                   when the gift is cancelled, or after 30 days. Nothing in this database can read it.
--   ig_gift_parcel  NEW, read-only: each real gift with Amazon's order status and parcels, from the MCF data the server
--                   already reads every 5 minutes. No name or address.
-- Run it BEFORE switching INSTAGRAM_GIFT_AMAZON on.
-- Written 2026-12-22. Undo: instagram_gift_go_live_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ig_gift_order drop constraint if exists ig_gift_order_mode_check;
alter table flowmerce.ig_gift_order add constraint ig_gift_order_mode_check check (mode in ('test', 'live'));
alter table flowmerce.ig_gift_order drop constraint if exists ig_gift_order_state_check;
alter table flowmerce.ig_gift_order add constraint ig_gift_order_state_check check (
  (mode = 'test' and state in ('test', 'cancelled'))
  or (mode = 'live' and state in ('checking', 'not_sent', 'with_amazon', 'cancelling', 'problem', 'cancelled')));

alter table flowmerce.ig_gift_order
  add column if not exists fee_cents      integer check (fee_cents >= 0),
  add column if not exists currency       text check (currency ~ '^[A-Z]{3}$'),
  add column if not exists arrive_from    date,
  add column if not exists arrive_by      date,
  add column if not exists sent_by        text,
  add column if not exists claimed_at     timestamptz,
  add column if not exists posted_at      timestamptz,
  add column if not exists accepted_at    timestamptz,
  add column if not exists reason         text check (length(reason) <= 300),
  add column if not exists filled_sent_on date;
comment on column flowmerce.ig_gift_order.claimed_at is 'When a person pressed Send: one send at a time.';
comment on column flowmerce.ig_gift_order.posted_at is
  'Set just before the order goes to Amazon, emptied when Amazon clearly refused it. While it is set, Amazon may have the '
  'order, so only the identical order may be sent again, under the same number.';
comment on column flowmerce.ig_gift_order.reason is
  'Why the gift is not sent or needs a look, in Flowmerce''s words with Amazon''s error code. Never Amazon''s own text, which can repeat an address.';
comment on column flowmerce.ig_gift_order.filled_sent_on is
  'The Gift sent date Flowmerce filled on the round for this order; a cancel takes back only that.';
comment on table flowmerce.ig_gift_order is
  'Flowmerce Instagram gift orders through Amazon MCF, tests and real ones: items = [{product, handle, variant_id, size, '
  'seller_sku, quantity, price_cents, price_typed, currency}]; order_ref = store code-GIFT-store date-count, Amazon''s '
  'sellerFulfillmentOrderId. No address, name, phone or packing-slip note here (see ig_gift_held).';
create index if not exists ig_gift_order_open on flowmerce.ig_gift_order (state) where state in ('checking', 'cancelling');

create table if not exists flowmerce.ig_gift_held (
  order_id    uuid primary key references flowmerce.ig_gift_order (id) on delete cascade,
  secret      text not null,
  created_at  timestamptz not null default now()
);
comment on table flowmerce.ig_gift_held is
  'Flowmerce Instagram: a gift''s delivery address and packing-slip note while it is being sent, encrypted by the server. '
  'Deleted when Amazon has the order, on cancel, when the creator is forgotten, or after 30 days.';

create or replace view flowmerce.ig_gift_parcel with (security_invoker = false) as
select g.id                          as order_id,
       o.status                      as order_status,
       o.synced_at,
       p.package_number,
       p.shipped_at,
       p.tracking_number,
       p.carrier_code,
       p.tracking_status,
       p.estimated_arrival_at,
       p.delivered_at,
       p.last_scan_at
from flowmerce.ig_gift_order g
join flowmerce.mcf_order o on o.store_id = g.store_id and o.seller_fulfillment_order_id = g.order_ref
left join flowmerce.mcf_package p on p.mcf_order_id = o.id
where g.mode = 'live';
comment on view flowmerce.ig_gift_parcel is
  'Flowmerce Instagram gift orders: Amazon''s order status and parcels of each real gift. Read-only, no address.';

alter table flowmerce.ig_gift_held enable row level security;
revoke all on flowmerce.ig_gift_held from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_gift_held to service_role;
revoke all on flowmerce.ig_gift_parcel from public, anon, authenticated;
grant select on flowmerce.ig_gift_parcel to service_role;

notify pgrst, 'reload schema';

commit;

-- Check after running (changes nothing):
--   select mode, state, count(*) from flowmerce.ig_gift_order group by 1, 2;     -- as before: test rows only
--   select count(*) as held from flowmerce.ig_gift_held;                          -- 0
--   select count(*) as parcels from flowmerce.ig_gift_parcel;                     -- 0
