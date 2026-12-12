-- =====================================================================================
-- Flowmerce · new database · Ads > Today: a reason for a Dismiss, a day for a Look again
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Why (owner, 11 Dec 2026, docs/plans/ads-today.md): Ads > Today is the media buyer's one list a
-- day. Each card can be marked Done, Dismissed with a reason, or set to come back on a day ("Look
-- again"). The marks already live in ads_action_status (shared with Actions and Diagnosis); they
-- had no room for the reason or the day.
--
-- What it does, all in one transaction (if any step fails, nothing at all is changed):
--   1. NEW optional columns ads_action_status.reason and .look_again (empty for every mark made
--      before, which therefore stay as they are).
--   2. NEW optional columns ads_action_history.reason and .look_again, so the log says why.
-- Changes no existing rows and no other table. Until this file is run, Ads > Today shows its list
-- but saving a mark says to run this file. The last statement shows what is there.
-- Written 2026-12-11. Undo: ads_today_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ads_action_status
  add column if not exists reason text check (reason is null or length(reason) between 1 and 300),
  add column if not exists look_again date;
comment on column flowmerce.ads_action_status.reason is
  'Flowmerce Ads > Today: why the card was dismissed (empty for a Done or an older mark).';
comment on column flowmerce.ads_action_status.look_again is
  'Flowmerce Ads > Today: the store day the card comes back (empty = it does not come back on a set day).';

alter table flowmerce.ads_action_history
  add column if not exists reason text check (reason is null or length(reason) between 1 and 300),
  add column if not exists look_again date;
comment on column flowmerce.ads_action_history.reason is
  'Flowmerce Ads > Today: the reason given with the mark.';
comment on column flowmerce.ads_action_history.look_again is
  'Flowmerce Ads > Today: the look-again day given with the mark.';

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name::text as "table", column_name::text as "column", data_type::text as type
from information_schema.columns
where table_schema = 'flowmerce'
  and table_name in ('ads_action_status', 'ads_action_history')
  and column_name in ('reason', 'look_again')
order by 1, 2;
