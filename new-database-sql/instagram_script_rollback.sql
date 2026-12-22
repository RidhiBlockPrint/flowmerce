-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_script.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes every shot plan and its earlier versions. The posts stay, with the words the plans put in their boxes
-- (Script, Shot list, Voiceover ...), which people can edit again. Switch INSTAGRAM_CONTENT_ENGINE off first, and look
-- at what will be lost:
--   select state, count(*), sum(cost_usd) from flowmerce.ig_script group by 1;
-- =====================================================================================

begin;

drop table if exists flowmerce.ig_script;

notify pgrst, 'reload schema';

commit;
