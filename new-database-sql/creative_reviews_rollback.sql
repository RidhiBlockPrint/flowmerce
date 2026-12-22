-- =====================================================================================
-- Flowmerce · new database · UNDO creative_reviews.sql
-- Removes both tables WITH the kept reviews and themes. The reviews stay in Judge.me; the themes would be paid for again.
-- Switch CREATIVE_REVIEWS off first.
-- Written 2026-12-22.
-- =====================================================================================

begin;
drop table if exists flowmerce.creative_review_theme;
drop table if exists flowmerce.creative_review;
notify pgrst, 'reload schema';
commit;
