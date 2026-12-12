-- =====================================================================================
-- Flowmerce · new database · UNDO of ads_today.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Removes the columns reason and look_again from flowmerce.ads_action_status and
-- flowmerce.ads_action_history. The reasons and look-again days saved since are lost; every mark
-- itself (done or skipped) and every history line stay. A card that was set to come back on a day
-- then counts as dismissed. Run it only after the Today code is undone: Ads > Today saves its marks
-- only with these columns.
-- Written 2026-12-11.
-- =====================================================================================

begin;

alter table flowmerce.ads_action_status
  drop column if exists reason,
  drop column if exists look_again;

alter table flowmerce.ads_action_history
  drop column if exists reason,
  drop column if exists look_again;

notify pgrst, 'reload schema';

commit;
