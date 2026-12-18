-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_calendar.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops the six Instagram tables WITH EVERY ROW IN THEM: every planned post, its steps, the idea bank, the team's
-- lists and settings, and their history. Only for dropping the Instagram calendar for good. To pause it, switch
-- INSTAGRAM_CALENDAR off instead: that keeps everything the team wrote.
-- Copy the rows out first if they are wanted: select * from flowmerce.ig_post; (and the other five).
-- Switch INSTAGRAM_CALENDAR off first, then run access_instagram_section_rollback.sql after this file.
-- =====================================================================================

begin;

drop table if exists flowmerce.ig_history;
drop table if exists flowmerce.ig_post_step;
drop table if exists flowmerce.ig_post;
drop table if exists flowmerce.ig_idea;
drop table if exists flowmerce.ig_list_item;
drop table if exists flowmerce.ig_setting;

notify pgrst, 'reload schema';

commit;
