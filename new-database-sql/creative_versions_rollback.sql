-- =====================================================================================
-- Flowmerce · new database · UNDO creative_versions.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Drops flowmerce.creative_version and flowmerce.creative_version_history with every row in them (the team's
-- status, owners, due dates, notes and approved words on the Video and Static briefs, and their history). Nothing
-- else is touched. Both brief pages then show their winners again but say saving is not ready.
-- =====================================================================================

begin;

drop table if exists flowmerce.creative_version_history;
drop table if exists flowmerce.creative_version;

notify pgrst, 'reload schema';

commit;
