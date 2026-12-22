-- =====================================================================================
-- Flowmerce · new database · Instagram: the month's focus, usual people, filming places and the bio link
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 22 Dec 2026 ("Approve as recommended, build phase A"; Flowmerce/docs/plans/instagram-content-planner-fixes.md).
-- Needs instagram_calendar.sql, instagram_creator_work.sql and instagram_gift_results.sql first. One file for all four
-- phases of the plan, so it is run once. Adds ONE NEW table, widens two lists of allowed words and adds ONE optional
-- column; no row that is there is changed or removed:
--   ig_focus            at most one row per store and month: what is coming (coming), the products to push (products) and
--                       how many posts to film a week (posts_a_week, empty = every day of the weekly series). version
--                       rises with every save, so two people cannot overwrite each other. (phase A)
--   ig_setting.key      may also be 'step_people' (who usually does each step, phase B) and 'bio_link' (what the bio link
--                       was last set to, phase D).
--   ig_list_item.kind   may also be 'place' (the team's filming places, phase C).
--   ig_post.place       the filming place of a post, a key from that list. Empty on every post there is. (phase C)
-- Until this file is run, Content names it and the week's ideas are written without a focus; the rest works as before.
-- Written 2026-12-22. Undo: instagram_month_plan_rollback.sql
-- =====================================================================================

begin;

create table if not exists flowmerce.ig_focus (
  store_id     uuid not null references flowmerce.store (id),
  month        date not null check (extract(day from month) = 1),
  coming       text not null default '' check (length(coming) <= 1000),
  products     jsonb not null default '[]' check (jsonb_typeof(products) = 'array'),
  posts_a_week smallint check (posts_a_week is null or posts_a_week between 0 and 7),
  version      integer not null default 1,
  updated_by   text,
  updated_at   timestamptz not null default now(),
  primary key (store_id, month)
);
comment on table flowmerce.ig_focus is
  'Flowmerce Instagram: what the team plans for a store''s month (month = its first day), given to Claude when '
  'the week''s '
  'ideas are written. posts_a_week empty = every day of the weekly series. version rises with every save.';

alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists', 'week_series', 'gift_margins', 'step_people', 'bio_link'));

alter table flowmerce.ig_list_item drop constraint if exists ig_list_item_kind_check;
alter table flowmerce.ig_list_item add constraint ig_list_item_kind_check
  check (kind in ('purpose', 'pillar', 'format', 'niche', 'found_via', 'channel', 'place'));

alter table flowmerce.ig_post add column if not exists place text;
alter table flowmerce.ig_post drop constraint if exists ig_post_place_check;
alter table flowmerce.ig_post add constraint ig_post_place_check check (place is null or length(place) <= 60);
comment on column flowmerce.ig_post.place is 'Where the post is filmed: a key of the team''s list of filming places.';

alter table flowmerce.ig_focus enable row level security;
revoke all on flowmerce.ig_focus from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.ig_focus to service_role;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select (select count(*) from information_schema.columns
         where table_schema = 'flowmerce' and table_name = 'ig_focus') as "focus columns (8 expected)",
       (select pg_get_constraintdef(c.oid) like '%step_people%' and pg_get_constraintdef(c.oid) like '%gift_margins%'
          from pg_constraint c
         where c.conname = 'ig_setting_key_check') as "settings allowed",
       (select pg_get_constraintdef(c.oid) like '%place%' from pg_constraint c
         where c.conname = 'ig_list_item_kind_check') as "places allowed",
       (select count(*) from flowmerce.ig_post) as "posts (unchanged)",
       (select count(*) from flowmerce.ig_post where place is not null) as "posts with a place (0 the first time)";
