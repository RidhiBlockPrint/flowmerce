-- =====================================================================================
-- Flowmerce · new database · UNDO creative_video_details.sql
-- Removes the table WITH every video's notes and what they cost. Switch CREATIVE_VIDEO_DETAILS off first.
-- Written 2026-12-22.
-- =====================================================================================

begin;
drop table if exists flowmerce.creative_video;
notify pgrst, 'reload schema';
commit;
