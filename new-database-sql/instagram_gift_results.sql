-- =====================================================================================
-- Flowmerce · new database · Instagram, gift totals and Amazon Attribution (part 4 of the gift go-live)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 (plan approved: Flowmerce/docs/plans/instagram-gift-go-live.md, 2.5, 2.6, 4.5 and 4.6; "build part 4,
-- the totals and Attribution"). Needs instagram_gift_go_live.sql and instagram_series_best_sellers.sql first.
--   ig_collab.gift_cost_same   ONE NEW optional column: whether the gift cost typed by hand is the same gift as the round's
--                              real order. Empty = nobody has answered.
--   ig_gift_link               NEW: the tagged Amazon Attribution link of each gift.
--   ig_gift_link_sales         NEW: what Amazon's report says per name and report period (clicks, purchases, units, sales in
--                              US cents). order_id is the gift it belongs to, empty while nobody knows; by_hand marks a name a
--                              person linked.
--   ig_gift_link_total, ig_gift_link_report   NEW read-only views: the figures added up per gift, and per report.
--   ig_save_link_report(...)   NEW function: saves one report in one step. The same period again replaces the old figures; a
--                              period that overlaps another one is not saved and the answer names that period.
--   ig_setting.key             may also be 'gift_margins': what is left of each $100 sold, per brand (L3).
-- Nothing that exists is changed or removed. Run it BEFORE switching INSTAGRAM_GIFT_RESULTS on.
-- Written 2026-12-22. Undo: instagram_gift_results_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ig_collab add column if not exists gift_cost_same boolean;
comment on column flowmerce.ig_collab.gift_cost_same is
  'Flowmerce Instagram: the typed gift cost is the same gift as the round''s real order, so only the order''s figures count. '
  'Empty = not answered.';

create table if not exists flowmerce.ig_gift_link (
  order_id    uuid primary key references flowmerce.ig_gift_order (id) on delete cascade,
  url         text not null unique check (char_length(url) between 20 and 2000),
  updated_by  text,
  updated_at  timestamptz not null default now()
);
comment on table flowmerce.ig_gift_link is
  'Flowmerce Instagram: the tagged Amazon Attribution link of a gift, as the team pasted it. One link for one gift.';

create table if not exists flowmerce.ig_gift_link_sales (
  id           bigint generated always as identity primary key,
  store_id     uuid not null references flowmerce.store (id),
  first_day    date not null,
  last_day     date not null,
  name         text check (char_length(name) between 1 and 200),
  order_id     uuid references flowmerce.ig_gift_order (id) on delete set null,
  by_hand      boolean not null default false,
  clicks       integer not null default 0,
  purchases    integer not null default 0,
  units        integer not null default 0,
  sales_cents  bigint not null default 0,
  uploaded_by  text,
  uploaded_at  timestamptz not null default now(),
  check (last_day >= first_day),
  unique (store_id, first_day, last_day, name)
);
create index if not exists ig_gift_link_sales_order on flowmerce.ig_gift_link_sales (order_id);
comment on table flowmerce.ig_gift_link_sales is
  'Flowmerce Instagram: Amazon Attribution''s figures per name and report period, US dollars in cents. The name is emptied '
  'when the creator is forgotten.';

create or replace view flowmerce.ig_gift_link_total with (security_invoker = true) as
  select order_id, store_id, sum(clicks)::bigint as clicks, sum(purchases)::bigint as purchases,
         sum(units)::bigint as units, sum(sales_cents)::bigint as sales_cents, max(last_day) as last_day
    from flowmerce.ig_gift_link_sales
   where order_id is not null
   group by order_id, store_id;

create or replace view flowmerce.ig_gift_link_report with (security_invoker = true) as
  select store_id, first_day, last_day, count(*)::bigint as names, count(order_id)::bigint as matched,
         sum(sales_cents)::bigint as sales_cents, max(uploaded_by) as uploaded_by, max(uploaded_at) as uploaded_at
    from flowmerce.ig_gift_link_sales
   group by store_id, first_day, last_day;

create or replace function flowmerce.ig_save_link_report(
  p_store uuid, p_first date, p_last date, p_rows jsonb, p_by text)
returns jsonb
language plpgsql
volatile
security invoker
set search_path to ''
as $$
declare
  clash record;
  linked jsonb;
begin
  if p_last < p_first or jsonb_array_length(p_rows) = 0 then
    raise exception 'ig_save_link_report: no rows, or the last day is before the first' using errcode = '22023';
  end if;
  -- One report of a store at a time, so two people cannot save overlapping periods at the same moment.
  perform pg_advisory_xact_lock(hashtextextended('ig_gift_link_sales:' || p_store::text, 0));
  select s.first_day, s.last_day into clash
    from flowmerce.ig_gift_link_sales s
   where s.store_id = p_store and s.first_day <= p_last and s.last_day >= p_first
     and not (s.first_day = p_first and s.last_day = p_last)
   order by s.first_day
   limit 1;
  if found then
    return jsonb_build_object('clash_first', clash.first_day, 'clash_last', clash.last_day);
  end if;
  -- A name a person linked to a gift stays linked in every later report, also when this same period is replaced.
  select coalesce(jsonb_object_agg(k.name, k.order_id), '{}'::jsonb) into linked
    from (select distinct on (s.name) s.name, s.order_id
            from flowmerce.ig_gift_link_sales s
           where s.store_id = p_store and s.by_hand and s.order_id is not null and s.name is not null
           order by s.name, s.uploaded_at desc, s.id desc) k;
  delete from flowmerce.ig_gift_link_sales
   where store_id = p_store and first_day = p_first and last_day = p_last;
  insert into flowmerce.ig_gift_link_sales
         (store_id, first_day, last_day, name, order_id, by_hand, clicks, purchases, units, sales_cents, uploaded_by)
  select p_store, p_first, p_last, r.name, coalesce(r.order_id, (linked ->> r.name)::uuid),
         r.order_id is null and linked ? r.name, r.clicks, r.purchases, r.units, r.sales_cents, p_by
    from jsonb_to_recordset(p_rows)
           as r(name text, order_id uuid, clicks integer, purchases integer, units integer, sales_cents bigint);
  return jsonb_build_object('saved', jsonb_array_length(p_rows));
end;
$$;
comment on function flowmerce.ig_save_link_report(uuid, date, date, jsonb, text) is
  'Flowmerce Instagram: saves one Amazon Attribution report. The same period replaces; an overlapping one is not saved and '
  'the answer names it.';

-- The settings list as instagram_series_best_sellers.sql left it, plus gift_margins.
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists', 'week_series', 'gift_margins'));

alter table flowmerce.ig_gift_link enable row level security;
alter table flowmerce.ig_gift_link_sales enable row level security;
revoke all on flowmerce.ig_gift_link, flowmerce.ig_gift_link_sales, flowmerce.ig_gift_link_total,
  flowmerce.ig_gift_link_report from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_gift_link, flowmerce.ig_gift_link_sales to service_role;
grant select on flowmerce.ig_gift_link_total, flowmerce.ig_gift_link_report to service_role;
revoke all on function flowmerce.ig_save_link_report(uuid, date, date, jsonb, text) from public, anon, authenticated;
grant execute on function flowmerce.ig_save_link_report(uuid, date, date, jsonb, text) to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from flowmerce.ig_gift_link) as links,
       (select count(*) from flowmerce.ig_gift_link_sales) as "report rows",
       (select count(*) from flowmerce.ig_collab where gift_cost_same is not null) as "answers about a typed cost",
       (select pg_get_constraintdef(c.oid) like '%gift_margins%' from pg_constraint c
         where c.conname = 'ig_setting_key_check') as "percentages allowed";
