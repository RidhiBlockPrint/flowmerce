-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_creator_work.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the two creator tables WITH EVERY ROW IN THEM (every creator researched and every gift round), deletes
-- part 2's rows from part 1's history, list and setting tables, and puts part 1's three allowed-value lists back
-- exactly as instagram_calendar.sql made them. Part 1's own rows (posts, steps, ideas, its lists) are not touched.
-- A reshare post planned from a gift round stays in the calendar as an ordinary post.
--
-- Before running it:
--   1. Switch INSTAGRAM_CREATOR_WORK off.
--   2. Back up: select * from flowmerce.ig_creator; select * from flowmerce.ig_collab; (copy the rows out).
--   3. Dry run, the rows step 1 below would delete (run alone, it changes nothing):
--        select 'history' as what, count(*) from flowmerce.ig_history where entity in ('creator', 'collab')
--        union all select 'lists', count(*) from flowmerce.ig_list_item where kind in ('niche', 'found_via', 'channel')
--        union all select 'settings', count(*) from flowmerce.ig_setting
--          where key in ('creator_scoring', 'creator_timings', 'creator_templates', 'creator_lists');
-- Order matters: step 1 removes the rows the narrower checks of step 2 would refuse.
-- =====================================================================================

begin;

-- 1. Part 2's rows in part 1's tables.
delete from flowmerce.ig_history where entity in ('creator', 'collab');
delete from flowmerce.ig_list_item where kind in ('niche', 'found_via', 'channel');
delete from flowmerce.ig_setting
  where key in ('creator_scoring', 'creator_timings', 'creator_templates', 'creator_lists');

-- 2. Part 1's checks, as instagram_calendar.sql made them.
alter table flowmerce.ig_history drop constraint if exists ig_history_entity_check;
alter table flowmerce.ig_history add constraint ig_history_entity_check
  check (entity in ('post', 'step', 'idea', 'list', 'setting'));
alter table flowmerce.ig_list_item drop constraint if exists ig_list_item_kind_check;
alter table flowmerce.ig_list_item add constraint ig_list_item_kind_check
  check (kind in ('purpose', 'pillar', 'format'));
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists'));

-- 3. The two tables.
drop table if exists flowmerce.ig_collab;
drop table if exists flowmerce.ig_creator;

notify pgrst, 'reload schema';

commit;
