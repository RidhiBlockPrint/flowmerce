-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_series_best_sellers.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the stored weekly series (both brands) and the best-sellers function, and puts ig_setting's key list
-- back as instagram_creator_work.sql made it. Posts already made by "Fill month" stay: they are ordinary posts.
-- Look first at what will be removed:
--   select value, updated_by, updated_at from flowmerce.ig_setting where key = 'week_series';
-- Order matters: step 1 removes the row the narrower check of step 2 would refuse.
-- =====================================================================================

begin;

-- 1. The weekly series.
delete from flowmerce.ig_setting where key = 'week_series';

-- 2. The key list without week_series.
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists'));

-- 3. Best-sellers.
drop function if exists flowmerce.ig_best_sellers(uuid, date, date, int);

notify pgrst, 'reload schema';

commit;
