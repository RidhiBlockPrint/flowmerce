-- =====================================================================================
-- Flowmerce · new database · Instagram, part 3 phase A: Instagram > Sales
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 18 Dec 2026 (plan approved "as recommended": Flowmerce/docs/plans/instagram-sales-and-creator-finder.md,
-- decision 1 = option A). Adds TWO READ-ONLY VIEWS over the Sync job's orders and changes no table and no row:
--   ig_visit_daily   orders COUNTED, never listed: per store, the store's day and how the buyer's first visit came
--                    (referrer host, utm_source, utm_medium in small letters, the sales channel), plus one 'all' row
--                    per store and day for the share of all orders. Each row carries three yes/no marks (test order,
--                    cancelled, fully refunded), the order count, the total and the refunds.
--   ig_visit_pages   the same, by the store page the visit first opened: its path only. Everything after ? or #
--                    (tracking values, fbclid, anything personal a link carries) is dropped here and never stored.
-- Which rows are Instagram, and which orders count (no test, cancelled or fully refunded orders; net = total minus
-- refunds), is decided in Python (src/flowmerce/modules/instagram/sales.py), where it has offline tests. The one rule
-- kept here is THE STORE'S DAY: each order's time turned into the date in flowmerce.store.timezone (Ridhi New York,
-- CPC Phoenix), as the other modules count days. No customer name, email, address or order number is in either view.
-- Until this file is run, Instagram > Sales says the views are missing. Run it BEFORE switching INSTAGRAM_SALES on.
-- Written 2026-12-18. Undo: instagram_sales_rollback.sql
-- =====================================================================================

begin;

create or replace view flowmerce.ig_visit_daily with (security_invoker = true) as
select o.store_id,
       (o.src_created_at at time zone s.timezone)::date as day,
       'visit'::text as kind,
       lower(substring(o.referring_site from '^(?:[a-zA-Z][a-zA-Z0-9+.-]*://)?([^/?#:]+)')) as referrer_host,
       lower(o.utm_source) as utm_source,
       lower(o.utm_medium) as utm_medium,
       o.source_name,
       coalesce(o.is_test, false) as is_test,
       o.cancelled_at is not null as cancelled,
       lower(coalesce(o.financial_status, '')) = 'refunded' as fully_refunded,
       o.currency,
       count(*)::integer as orders,
       sum(o.total) as total,
       sum(coalesce(o.total_refunded, 0)) as refunded
  from flowmerce.shop_order o
  join flowmerce.store s on s.id = o.store_id
 where o.src_created_at is not null
 group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11
union all
select o.store_id,
       (o.src_created_at at time zone s.timezone)::date,
       'all'::text,
       null, null, null, null,
       coalesce(o.is_test, false),
       o.cancelled_at is not null,
       lower(coalesce(o.financial_status, '')) = 'refunded',
       o.currency,
       count(*)::integer,
       sum(o.total),
       sum(coalesce(o.total_refunded, 0))
  from flowmerce.shop_order o
  join flowmerce.store s on s.id = o.store_id
 where o.src_created_at is not null
 group by 1, 2, 8, 9, 10, 11;
comment on view flowmerce.ig_visit_daily is
  'Flowmerce Instagram > Sales: orders counted per store, store day (flowmerce.store.timezone) and first visit '
  '(kind visit), plus kind all = every order of the day. Rules on which rows count live in instagram/sales.py.';

create or replace view flowmerce.ig_visit_pages with (security_invoker = true) as
select o.store_id,
       (o.src_created_at at time zone s.timezone)::date as day,
       coalesce(nullif(regexp_replace(split_part(split_part(o.landing_site, '?', 1), '#', 1),
                                      '^[a-zA-Z][a-zA-Z0-9+.-]*://[^/]*', ''), ''), '/') as landing_path,
       lower(substring(o.referring_site from '^(?:[a-zA-Z][a-zA-Z0-9+.-]*://)?([^/?#:]+)')) as referrer_host,
       lower(o.utm_source) as utm_source,
       lower(o.utm_medium) as utm_medium,
       o.source_name,
       coalesce(o.is_test, false) as is_test,
       o.cancelled_at is not null as cancelled,
       lower(coalesce(o.financial_status, '')) = 'refunded' as fully_refunded,
       o.currency,
       count(*)::integer as orders,
       sum(o.total) as total,
       sum(coalesce(o.total_refunded, 0)) as refunded
  from flowmerce.shop_order o
  join flowmerce.store s on s.id = o.store_id
 where o.src_created_at is not null and o.landing_site is not null
 group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11;
comment on view flowmerce.ig_visit_pages is
  'Flowmerce Instagram > Sales: orders counted per store, store day and the first page opened (path only, no '
  'query string). Read only when the team opens "Where they landed".';

revoke all on flowmerce.ig_visit_daily, flowmerce.ig_visit_pages from public, anon, authenticated;
grant select on flowmerce.ig_visit_daily, flowmerce.ig_visit_pages to service_role;

notify pgrst, 'reload schema';

commit;
