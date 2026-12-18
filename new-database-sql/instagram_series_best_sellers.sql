-- =====================================================================================
-- Flowmerce · new database · Instagram: weekly series and best-sellers
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 18 Dec 2026 ("Build both"; Flowmerce/docs/plans/instagram-calendar.md, section 9.3 items 1 and 6):
--   1. ig_setting.key may also be 'week_series': each brand's fixed week of series (Monday The Cotton Edit, Friday
--      The Friday Deal Drop, ...), kept on Instagram > Lists and used by "Fill month" on the calendar. No new table.
--   2. ig_best_sellers(store, first day, last day, how many): a READ-ONLY function counting the store's products by
--      units sold between two of the STORE'S days (flowmerce.store.timezone: Ridhi New York, CPC Phoenix), for the
--      "Best-sellers" list on a post. It counts the Sync job's orders and changes nothing. Test, cancelled, fully
--      refunded and re-shipped orders do not count. It answers product handle, title, units and orders only: no
--      money, no customer, no order number. Measured 18 Dec 2026: Ridhi's whole 2026 in 0.3 s.
--      Units are the quantities ORDERED: an item later removed or refunded on a partly refunded order still counts,
--      as the Sync job keeps no current quantity per line. Good enough to rank products, not a stock or money figure.
-- Until this file is run, the Lists page cannot save a weekly series (the key is refused) and the Best-sellers list
-- says the function is missing; everything else works as before.
-- Written 2026-12-18. Undo: instagram_series_best_sellers_rollback.sql
-- =====================================================================================

begin;

-- 1. The weekly series setting (the list as instagram_creator_work.sql left it, plus week_series).
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists', 'week_series'));

-- 2. Best-sellers.
create or replace function flowmerce.ig_best_sellers(p_store uuid, p_first date, p_last date, p_limit int)
returns table (handle text, title text, units bigint, orders bigint)
language sql
stable
security invoker
set search_path to ''
as $$
  with lines as (
    select coalesce(l.product_external_id, 'title:' || lower(l.title)) as k,
           l.product_external_id, l.title, l.quantity, l.order_id
      from flowmerce.order_line l
      join flowmerce.shop_order o on o.id = l.order_id
      join flowmerce.store s on s.id = o.store_id
     where o.store_id = p_store
       and not coalesce(o.is_test, false)
       and not coalesce(o.is_reship, false)
       and o.cancelled_at is null
       and lower(coalesce(o.financial_status, '')) <> 'refunded'
       and (o.src_created_at at time zone s.timezone)::date between p_first and p_last
       and coalesce(l.quantity, 0) > 0
  )
  select pr.handle,
         coalesce(pr.title, max(x.title)) as title,
         sum(x.quantity)::bigint as units,
         count(distinct x.order_id)::bigint as orders
    from lines x
    left join flowmerce.product pr on pr.store_id = p_store and pr.external_id = x.product_external_id
   group by x.k, pr.handle, pr.title
   order by units desc, orders desc, title
   limit least(greatest(coalesce(p_limit, 10), 1), 50);
$$;
comment on function flowmerce.ig_best_sellers(uuid, date, date, int) is
  'Flowmerce Instagram: a store''s products by units sold between two store days (no test, cancelled, fully refunded '
  'or re-shipped orders). Read only, on a post''s Best-sellers list.';

revoke all on function flowmerce.ig_best_sellers(uuid, date, date, int) from public, anon, authenticated;
grant execute on function flowmerce.ig_best_sellers(uuid, date, date, int) to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace
         where n.nspname = 'flowmerce' and p.proname = 'ig_best_sellers') as "best-sellers function",
       pg_get_constraintdef(c.oid) like '%week_series%' as "weekly series allowed"
  from pg_constraint c
 where c.conname = 'ig_setting_key_check';
