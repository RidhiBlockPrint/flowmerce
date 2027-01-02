-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_edit_prompts.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the editing prompts from every post. Look first at what will be lost:
--   select id, title, edit_prompts from flowmerce.ig_post where edit_prompts is not null;
-- Run it only after the code that reads the column is gone, or no post opens.
-- =====================================================================================

begin;

alter table flowmerce.ig_post drop constraint if exists ig_post_edit_prompts_check;
alter table flowmerce.ig_post drop column if exists edit_prompts;

notify pgrst, 'reload schema';

commit;
