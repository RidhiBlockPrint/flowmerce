-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_post_extras.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes props, the pinned comment and the story frames from every post. Look first at what will be lost:
--   select id, title, props, pinned_comment, story_frames from flowmerce.ig_post
--   where props is not null or pinned_comment is not null or story_frames <> '[]';
-- Run it only after the code that reads the columns is gone (the app version before 18 Dec 2026's post extras), or
-- opening a post and the work lists will say the column is missing.
-- =====================================================================================

begin;

alter table flowmerce.ig_post drop constraint if exists ig_post_props_check;
alter table flowmerce.ig_post drop constraint if exists ig_post_pinned_comment_check;
alter table flowmerce.ig_post drop constraint if exists ig_post_story_frames_check;
alter table flowmerce.ig_post drop column if exists props;
alter table flowmerce.ig_post drop column if exists pinned_comment;
alter table flowmerce.ig_post drop column if exists story_frames;

notify pgrst, 'reload schema';

commit;
