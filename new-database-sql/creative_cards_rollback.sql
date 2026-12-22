-- =====================================================================================
-- Flowmerce · new database · UNDO creative_cards.sql
-- Removes the To make board's two tables WITH every card and its history. Switch CREATIVE_TO_MAKE off first.
-- Written 2026-12-22.
-- =====================================================================================

begin;
drop table if exists flowmerce.creative_card_history;
drop table if exists flowmerce.creative_card;
notify pgrst, 'reload schema';
commit;
