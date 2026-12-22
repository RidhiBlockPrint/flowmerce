-- =====================================================================================
-- Flowmerce · new database · Instagram, Send a gift (TEST ONLY): gift orders
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 21 Dec 2026 (plan approved "as recommended": Flowmerce/docs/plans/instagram-gift-orders.md). Needs
-- instagram_creator_work.sql first. Adds ONE NEW table and ONE NEW read-only view, and changes no existing row:
--   ig_gift_order   one row per gift order the social media team makes for a gift round: its number
--                   (e.g. RBP-GIFT-20261221-01, never a creator's name), the prints and sizes with Amazon's seller
--                   SKU and quantity, and the shipping speed. In this step every row is a TEST: nothing is sent to
--                   Amazon.
--   ig_gift_stock   read-only: one row per live size of each product with Amazon's stock for it (flowmerce.fba_stock
--                   of the same store, matched by variant or seller SKU, as Shipping's order_stock view does). A size
--                   Amazon lists under two seller SKUs gives two rows, never one added-up row, so a gift order always
--                   names one SKU. A size with no Amazon row has an empty seller_sku ("not at Amazon", not 0).
--                   as_of = when Flowmerce last saved Amazon's figure (the Droplet reads it every 6 hours).
-- There is NO column for any part of a delivery address, a name, a phone number or the packing-slip note, by design:
-- the server checks them and throws them away (a note to a creator naturally carries their name). Until this file is run, Instagram > Gift orders says the table is missing. Run it
-- BEFORE switching INSTAGRAM_GIFT_ORDERS on.
-- Written 2026-12-21. Undo: instagram_gift_orders_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_gift_order (
  id            uuid primary key,
  workspace_id  uuid not null references flowmerce.workspace (id),
  store_id      uuid not null references flowmerce.store (id),
  collab_id     uuid not null references flowmerce.ig_collab (id) on delete cascade,
  order_ref     text not null unique check (order_ref ~ '^[A-Z]{2,4}-GIFT-[0-9]{8}-[0-9]{2,3}$' and length(order_ref) <= 40),
  mode          text not null default 'test' check (mode in ('test')),
  state         text not null default 'test' check (state in ('test', 'cancelled')),
  items         jsonb not null check (jsonb_typeof(items) = 'array' and jsonb_array_length(items) between 1 and 5),
  speed         text not null check (speed in ('Standard', 'Expedited', 'Priority')),
  checked       boolean not null default false,
  version       integer not null default 1,
  created_by    text,
  created_at    timestamptz not null default now(),
  cancelled_by  text,
  cancelled_at  timestamptz
);
create index if not exists ig_gift_order_store on flowmerce.ig_gift_order (store_id, created_at desc);
create index if not exists ig_gift_order_collab on flowmerce.ig_gift_order (collab_id);
comment on table flowmerce.ig_gift_order is
  'Flowmerce Instagram gift orders through Amazon MCF (TEST ONLY until the go-live plan): items = [{product, handle, '
  'variant_id, size, seller_sku, quantity}]; order_ref = store code-GIFT-store date-count, Amazon''s '
  'sellerFulfillmentOrderId later. checked = the address and packing-slip note passed the checks; neither is ever '
  'stored here, nor any name or phone.';

create or replace view flowmerce.ig_gift_stock with (security_invoker = false) as
select p.store_id,
       p.handle,
       p.title                       as product_title,
       v.id                          as variant_id,
       v.title                       as size,
       v.sku,
       f.seller_sku,
       f.fulfillable,
       f.as_of
from flowmerce.product p
join flowmerce.variant v on v.product_id = p.id and v.removed_at is null
left join flowmerce.fba_stock f
  on f.store_id = p.store_id and (f.variant_id = v.id or f.seller_sku = v.sku)
where p.removed_at is null;
comment on view flowmerce.ig_gift_stock is
  'Flowmerce Instagram gift orders: each live size of a product with Amazon''s stock per seller SKU. Read-only.';

alter table flowmerce.ig_gift_order enable row level security;
revoke all on flowmerce.ig_gift_order from public, anon, authenticated;
grant select, insert, update on flowmerce.ig_gift_order to service_role;
revoke all on flowmerce.ig_gift_stock from public, anon, authenticated;
grant select on flowmerce.ig_gift_stock to service_role;

notify pgrst, 'reload schema';

commit;

-- Check after running (changes nothing): the table is there, empty, and only the server's key may use it.
--   select count(*) as gift_orders from flowmerce.ig_gift_order;
--   select count(*) as sizes, count(seller_sku) as at_amazon from flowmerce.ig_gift_stock;
--   select grantee, privilege_type from information_schema.role_table_grants
--    where table_schema = 'flowmerce' and table_name = 'ig_gift_order' order by 1, 2;
