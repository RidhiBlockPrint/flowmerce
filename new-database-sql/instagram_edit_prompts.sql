-- =====================================================================================
-- Flowmerce · new database · Instagram: an Editing prompts box on a post
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 31 Dec 2026 ("Add the box"): the prompts the editor pastes into the video or picture tool, one for each
-- 3-second shot of a reel or slide of a carousel. Until now they were kept in the Shot list.
--   edit_prompts   text, at most 10,000 characters.
-- Existing posts get an empty box; no row changes. Until this file is run, the code that reads the column cannot open
-- a post: run it BEFORE that code is used, locally and on the Droplet. The app without that code does not notice it.
-- Written 2026-12-31. Undo: instagram_edit_prompts_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ig_post add column if not exists edit_prompts text;

alter table flowmerce.ig_post drop constraint if exists ig_post_edit_prompts_check;
alter table flowmerce.ig_post add constraint ig_post_edit_prompts_check
  check (edit_prompts is null or length(edit_prompts) <= 10000);

comment on column flowmerce.ig_post.edit_prompts is
  'The editing prompts, one a shot or slide, written for Editing. Owner, 31 Dec 2026.';

notify pgrst, 'reload schema';

commit;
