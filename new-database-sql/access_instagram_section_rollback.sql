-- =====================================================================================
-- Flowmerce · new database · UNDO access_instagram_section.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run.
--
-- Takes 'instagram' out of flowmerce.access_sections() again. Switch INSTAGRAM_CALENDAR off first, and take the
-- Instagram level off every role in Settings → Team, or the database will refuse those roles' next save.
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

select flowmerce.access_sections() as "sections";
