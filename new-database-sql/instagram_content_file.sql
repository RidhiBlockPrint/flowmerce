-- =====================================================================================
-- Flowmerce · new database · Instagram: a content-file link on a gift round
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 18 Dec 2026 ("Build items 1 to 3", replacing the influencer Excel sheets): the CPC sheet's "dropbox
-- uploaded" column becomes one optional box on a gift round, the link to the creator's video or photos where the
-- team keeps them (Dropbox, Drive). https links only, at most 500 characters. Nothing else changes; existing rounds
-- get an empty box.
-- Until this file is run, Instagram > Collaborations and Today's Creators group cannot read gift rounds (they name
-- the missing column): run it BEFORE the code that reads the column is used, locally and on the Droplet.
-- Written 2026-12-18. Undo: instagram_content_file_rollback.sql
-- =====================================================================================

begin;

alter table flowmerce.ig_collab add column if not exists content_file_url text;
alter table flowmerce.ig_collab drop constraint if exists ig_collab_content_file_url_check;
alter table flowmerce.ig_collab add constraint ig_collab_content_file_url_check
  check (content_file_url is null or (content_file_url like 'https://%' and length(content_file_url) <= 500));
comment on column flowmerce.ig_collab.content_file_url is
  'Link to the creator''s content files (Dropbox, Drive), typed by the team on Instagram > Collaborations. Owner, 18 Dec 2026.';

notify pgrst, 'reload schema';

commit;
