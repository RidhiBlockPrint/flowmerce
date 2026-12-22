-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_edit_brief.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Deletes every stored edit brief, who confirmed which clips, what the briefs cost, and what is known about the raw
-- clips (watching them again costs money). Posts, steps and the clips in Dropbox are not touched. Briefs the team
-- already copied or downloaded keep working.
--
-- Before running it:
--   1. Switch INSTAGRAM_EDIT_BRIEF off.
--   2. Back up: select * from flowmerce.ig_edit_brief;  select * from flowmerce.ig_clip_log;  (copy the rows out).
-- =====================================================================================

begin;

drop table if exists flowmerce.ig_edit_brief;
drop table if exists flowmerce.ig_clip_log;

notify pgrst, 'reload schema';

commit;
