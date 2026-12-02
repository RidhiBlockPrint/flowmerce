-- =====================================================================================
-- Flowmerce · new database · UNDO cro_ads_creative_columns.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops every column and table that file added. Anything stored in them since is LOST:
-- the three new tables (ads_action_status, ads_action_history, creative_concept) with all their rows, and the
-- added columns' values in cro_alarm_rule, cro_alert, cro_change_log, cro_experiment, ads_account, ads_campaign,
-- ads_ad, ads_daily and fx_rate. Nothing else in those tables is touched.
-- =====================================================================================

begin;

drop table if exists flowmerce.ads_action_status;
drop table if exists flowmerce.ads_action_history;
drop table if exists flowmerce.creative_concept;

alter table flowmerce.cro_alarm_rule
  drop column if exists product_keyword, drop column if exists last_checked_at,
  drop column if exists updated_by,      drop column if exists updated_at;
alter table flowmerce.cro_alert      drop column if exists period_date;
alter table flowmerce.cro_change_log drop column if exists owner;
alter table flowmerce.cro_experiment
  drop column if exists name, drop column if exists owner, drop column if exists rec_key, drop column if exists updated_at;

alter table flowmerce.ads_account  drop column if exists last_full_at, drop column if exists first_day;
alter table flowmerce.ads_campaign
  drop column if exists src_created_at, drop column if exists budget_changed_at, drop column if exists channel;
alter table flowmerce.ads_ad
  drop column if exists post_id, drop column if exists lt_spend, drop column if exists lt_purchases,
  drop column if exists lt_value, drop column if exists lt_at;
alter table flowmerce.ads_daily
  drop column if exists video_p95, drop column if exists video_plays, drop column if exists video_watch_seconds;
alter table flowmerce.fx_rate drop column if exists created_at;

notify pgrst, 'reload schema';

commit;

select 'CRO, Ads and Creative additions removed' as result;
