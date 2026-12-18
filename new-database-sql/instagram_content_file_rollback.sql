-- =====================================================================================
-- Flowmerce · new database · UNDO instagram_content_file.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Removes the content-file link from every gift round. Look first at what will be lost:
--   select id, content_file_url from flowmerce.ig_collab where content_file_url is not null;
-- Run it only after the code that reads the column is gone (the app version before 18 Dec 2026's content-file
-- change), or Collaborations will say the column is missing.
-- =====================================================================================

begin;

alter table flowmerce.ig_collab drop constraint if exists ig_collab_content_file_url_check;
alter table flowmerce.ig_collab drop column if exists content_file_url;

notify pgrst, 'reload schema';

commit;
