-- =====================================================================================
-- Flowmerce · new database · UNDO creative_card_result.sql
-- Removes the stored results of the cards' tests and what Claude learns from them. The cards and the lines already in
-- their history stay. Switch CREATIVE_TEST_PLAN off first.
-- Written 2026-12-29.
-- =====================================================================================

begin;
alter table flowmerce.creative_card
  drop column if exists result,
  drop column if exists result_on;
notify pgrst, 'reload schema';
commit;
