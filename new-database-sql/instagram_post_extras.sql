-- =====================================================================================
-- Flowmerce · new database · Instagram: props, a pinned comment and story frames on a post
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 18 Dec 2026 ("Build as recommended"; plan Flowmerce/docs/plans/instagram-calendar-sheet-gaps.md): three
-- boxes the brands' content-calendar sheets keep per post, until now kept in Notes:
--   props           what the shoot needs (team only), at most 1,000 characters;
--   pinned_comment  the comment to pin under the post once it is up, at most 1,000 characters;
--   story_frames    the Story frames that go with the post: a list of at most 10 frames, each
--                   {"text", "sticker", "asset"}.
-- Existing posts get empty boxes. Until this file is run, opening a post and the work lists (Today, Scripting,
-- Shoot & edit, Verification) name the missing column: run it BEFORE the code that reads the columns is used,
-- locally and on the Droplet.
-- Written 2026-12-18. Undo: instagram_post_extras_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ig_post add column if not exists props text;
alter table flowmerce.ig_post add column if not exists pinned_comment text;
alter table flowmerce.ig_post add column if not exists story_frames jsonb not null default '[]';

alter table flowmerce.ig_post drop constraint if exists ig_post_props_check;
alter table flowmerce.ig_post add constraint ig_post_props_check
  check (props is null or length(props) <= 1000);
alter table flowmerce.ig_post drop constraint if exists ig_post_pinned_comment_check;
alter table flowmerce.ig_post add constraint ig_post_pinned_comment_check
  check (pinned_comment is null or length(pinned_comment) <= 1000);
alter table flowmerce.ig_post drop constraint if exists ig_post_story_frames_check;
alter table flowmerce.ig_post add constraint ig_post_story_frames_check
  check (jsonb_typeof(story_frames) = 'array' and jsonb_array_length(story_frames) <= 10);

comment on column flowmerce.ig_post.props is
  'What the shoot needs, written by the team at Shoot. Owner, 18 Dec 2026.';
comment on column flowmerce.ig_post.pinned_comment is
  'The comment to pin under the post once it is up, written at Script. Owner, 18 Dec 2026.';
comment on column flowmerce.ig_post.story_frames is
  'The Story frames that go with the post: [{"text", "sticker", "asset"}], at most 10. Owner, 18 Dec 2026.';

notify pgrst, 'reload schema';

commit;
