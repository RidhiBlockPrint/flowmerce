-- =====================================================================================
-- Flowmerce · new database · Access: a section of its own for Instagram
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 17 Dec 2026 (Flowmerce/docs/plans/instagram-calendar.md): the Instagram team gets Hidden / View only /
-- Full on the new Instagram module in Settings → Team, like the other sections.
--
-- Changes one thing: flowmerce.access_sections() lists 'instagram' after 'creators'. No row is changed; until a
-- role is given the new section, it is hidden for everyone but owners and admins (a section left out is hidden).
-- Run this BEFORE switching INSTAGRAM_CALENDAR on: with the switch on, Settings → Team saves a level for
-- 'instagram', which the database refuses until this has run.
--
-- Written 2026-12-17. Undo: access_instagram_section_rollback.sql
-- =====================================================================================

begin;

create or replace function flowmerce.access_sections()
returns text[]
language sql
immutable
set search_path to ''
as $$ select array['home', 'seo', 'shipping', 'cro', 'ads', 'creative', 'creators', 'instagram']::text[]; $$;
comment on function flowmerce.access_sections() is
  'Flowmerce access roles: the sections a level can be set for. Settings is not one (owners and admins only). '
  'creators = Creative > My creatives (added 14 Dec 2026); instagram = the Instagram module (added 17 Dec 2026).';

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select flowmerce.access_sections() as "sections";
