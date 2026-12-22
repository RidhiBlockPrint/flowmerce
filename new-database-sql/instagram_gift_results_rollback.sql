-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_gift_results.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run.
--
-- Removes every saved Amazon link, every uploaded Attribution report, the answers about typed gift costs and the
-- percentages. Gift orders, rounds and their typed costs are not touched. First switch INSTAGRAM_GIFT_RESULTS off, and
-- keep a copy if the figures matter: the links must otherwise be pasted, and the reports uploaded, again.
--   select * from flowmerce.ig_gift_link;   select * from flowmerce.ig_gift_link_sales;
--   select id, gift_cost_same from flowmerce.ig_collab where gift_cost_same is not null;
-- =====================================================================================

begin;

drop function if exists flowmerce.ig_save_link_report(uuid, date, date, jsonb, text);
drop view if exists flowmerce.ig_gift_link_total;
drop view if exists flowmerce.ig_gift_link_report;
drop table if exists flowmerce.ig_gift_link_sales;
drop table if exists flowmerce.ig_gift_link;
alter table flowmerce.ig_collab drop column if exists gift_cost_same;

delete from flowmerce.ig_setting where key = 'gift_margins';
alter table flowmerce.ig_setting drop constraint if exists ig_setting_key_check;
alter table flowmerce.ig_setting add constraint ig_setting_key_check
  check (key in ('lead_times', 'days_off', 'lists', 'creator_scoring', 'creator_timings', 'creator_templates',
                 'creator_lists', 'week_series'));

notify pgrst, 'reload schema';

commit;
