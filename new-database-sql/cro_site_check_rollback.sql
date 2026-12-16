-- =====================================================================================
-- Flowmerce · new database · UNDO of cro_site_check.sql (CRO Site health tap checks)
-- Run only after the code that reads it is gone, or CRO_TAP_CHECKS is off (the tab then shows
-- nothing new). Removes the table and its rows; nothing else. Written 2026-12-16.
-- =====================================================================================

begin;
drop table if exists flowmerce.cro_site_check;
notify pgrst, 'reload schema';
commit;
