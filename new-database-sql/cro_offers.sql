-- =====================================================================================
-- Flowmerce · new database · CRO Offers calendar (phase 1: offers from the homepage reads)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Adds ONE column (Flowmerce/docs/plans/cro-offers-calendar.md, owner approved phase 1 on 12 Dec 2026):
--   * flowmerce.cro_homepage_read.offers (jsonb, empty until filled): the offers each homepage showed that week
--     (biggest % off, $ off, free-shipping threshold, codes, deadline, events). The weekly homepage read saves it with
--     each new read and fills it for rows read earlier, from their own stored sections, a few at a time.
-- Needs cro_homepage.sql run first. Changes no data: existing rows keep everything they have. The last statement
-- prints a short report.
-- Written 2026-12-12. Undo: cro_offers_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.cro_homepage_read add column if not exists offers jsonb;

comment on column flowmerce.cro_homepage_read.offers is
  'Offers the homepage showed that week (cro/homepage_offers.py); null = not read yet or the page was not read.';

notify pgrst, 'reload schema';

commit;

-- ------------------------------------------------------------------ report: what is there now
select count(*) as "homepage reads",
       count(offers) as "with offers filled",
       count(*) filter (where status = 'read' and offers is null) as "waiting to be filled"
from flowmerce.cro_homepage_read;
