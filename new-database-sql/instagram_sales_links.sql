-- =====================================================================================
-- Flowmerce · new database · Instagram > Sales: sales from our own links (by post format)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 21 Dec 2026 ("Build it now", after the read-only count of the same day found no such order yet; plan
-- Flowmerce/docs/plans/instagram-look.md, phase D, "Sales from our own links"). Adds ONE READ-ONLY VIEW over the
-- Sync job's orders and changes no table and no row:
--   ig_visit_links   orders COUNTED, never listed: per store, the store's day and the tags of the buyer's first
--                    visit when it came through one of OUR OWN Instagram links (utm_source=instagram,
--                    utm_medium=social, as Flowmerce's tracked links write them): the link's campaign (a post's short
--                    name, or bio, story or the team's own word) and its content (the post's format). Each row carries
--                    the same three marks as ig_visit_daily (test, cancelled, fully refunded), the order count, the
--                    total and the refunds.
-- Which orders count, the format names and the top links are decided in Python
-- (src/flowmerce/modules/instagram/sales_links.py), with offline tests. The store's day is worked out here, as in
-- instagram_sales.sql (flowmerce.store.timezone). No customer name, email, address or order number is in the view.
-- Until this file is run, the "Sales from our own links" card says the view is missing; the rest of Sales works.
-- Written 2026-12-21. Undo: instagram_sales_links_rollback.sql
-- =====================================================================================

begin;

create or replace view flowmerce.ig_visit_links with (security_invoker = true) as
select o.store_id,
       (o.src_created_at at time zone s.timezone)::date as day,
       lower(o.utm_source) as utm_source,
       lower(o.utm_medium) as utm_medium,
       lower(o.utm_campaign) as utm_campaign,
       lower(o.utm_content) as utm_content,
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
   and lower(o.utm_source) = 'instagram'
   and lower(o.utm_medium) = 'social'
 group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10;
comment on view flowmerce.ig_visit_links is
  'Flowmerce Instagram > Sales: orders counted per store, store day and the campaign and content tags of a first '
  'visit through our own Instagram links. Read only when the team opens "Sales from our own links".';

revoke all on flowmerce.ig_visit_links from public, anon, authenticated;
grant select on flowmerce.ig_visit_links to service_role;

notify pgrst, 'reload schema';

commit;
