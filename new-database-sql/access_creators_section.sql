-- =====================================================================================
-- Flowmerce · new database · Access: a section of its own for Creative > My creatives
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 14 Dec 2026: editors and designers get only Creative > My creatives (their ads' figures, no money), not
-- the rest of Creative Strategist, whose pages show spend and sales. So it is a section of its own in
-- Settings → Team, with Hidden / View only / Full like the others. People with Creative itself open it too
-- (Flowmerce's rule, seo/section_access.py ALSO_OPENED_BY).
--
-- Changes one thing: flowmerce.access_sections() lists 'creators' after 'creative'. No row is changed; until a role
-- is given the new section, it is hidden for everyone but owners and admins (a section left out is hidden).
-- Run this BEFORE switching CREATIVE_CREATORS on: with the switch on, Settings → Team saves a level for 'creators',
-- which the database refuses until this has run.
--
-- Written 2026-12-14. Undo: access_creators_section_rollback.sql
-- =====================================================================================

begin;

create or replace function flowmerce.access_sections()
returns text[]
language sql
immutable
set search_path to ''
as $$ select array['home', 'seo', 'shipping', 'cro', 'ads', 'creative', 'creators']::text[]; $$;
comment on function flowmerce.access_sections() is
  'Flowmerce access roles: the sections a level can be set for. Settings is not one (owners and admins only). '
  'creators = Creative > My creatives (added 14 Dec 2026).';

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select flowmerce.access_sections() as "sections";
