-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_month_plan.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the months' focus, the usual people, the bio link note, the list of filming places and the place of each post.
-- Posts, scripts, shoot dates and the people already given to steps stay. Switch INSTAGRAM_CONTENT_ENGINE off first, and
-- look at what will be lost:
--   select store_id, month, coming, posts_a_week from flowmerce.ig_focus order by month;
--   select key, value from flowmerce.ig_setting where key in ('step_people', 'bio_link');
--   select place, count(*) from flowmerce.ig_post where place is not null group by 1;
-- =====================================================================================

begin;

drop table if exists flowmerce.ig_focus;

delete from flowmerce.ig_setting where key in ('step_people', 'bio_link');
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists', 'week_series', 'gift_margins'));

delete from flowmerce.ig_list_item where kind = 'place';
alter table flowmerce.ig_list_item drop constraint if exists ig_list_item_kind_check;
alter table flowmerce.ig_list_item add constraint ig_list_item_kind_check
  check (kind in ('purpose', 'pillar', 'format', 'niche', 'found_via', 'channel'));

alter table flowmerce.ig_post drop constraint if exists ig_post_place_check;
alter table flowmerce.ig_post drop column if exists place;

notify pgrst, 'reload schema';

commit;
