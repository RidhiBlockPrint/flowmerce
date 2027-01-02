-- =====================================================================================
-- Flowmerce · new database · Creative Strategist > the result of a card's test
-- Run in Supabase → SQL Editor AFTER creative_cards.sql: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 29 Dec 2026 (part 4 of docs/plans/creative-next-ads.md). Two NEW optional columns; no existing value is changed,
-- and the code that is live today does not notice them:
--   creative_card.result      where the test of the card's ad stands: its stage, the day of the next possible answer, the
--                             store's usual viewer figures and, once answered, the lesson in one line. No money figures.
--   creative_card.result_on   the ad account's date of that answer (or of the last look, while there is none)
-- Until this file is run a card's page still works its result out when opened; the board shows none and no lesson is kept.
--
-- Written 2026-12-29. Run by the owner on 2026-12-31. Undo: creative_card_result_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.creative_card
  add column if not exists result jsonb
    constraint creative_card_result_is_object check (result is null or jsonb_typeof(result) = 'object'),
  add column if not exists result_on date;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select table_name as "table", column_name as "column"
from information_schema.columns
where table_schema = 'flowmerce' and table_name = 'creative_card' and column_name in ('result', 'result_on')
order by 1, 2;
