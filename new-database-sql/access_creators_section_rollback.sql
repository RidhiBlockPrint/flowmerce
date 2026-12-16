-- =====================================================================================
-- Flowmerce · new database · UNDO access_creators_section.sql
-- Switch CREATIVE_CREATORS off first. Takes 'creators' out of every role's levels (so each role stays valid), then
-- out of flowmerce.access_sections(). People who had only that section then see nothing until given another.
-- Written 2026-12-14.
-- =====================================================================================

begin;

update flowmerce.access_role
   set section_levels = section_levels - 'creators'
 where section_levels ? 'creators';

create or replace function flowmerce.access_sections()
returns text[]
language sql
immutable
set search_path to ''
as $$ select array['home', 'seo', 'shipping', 'cro', 'ads', 'creative']::text[]; $$;
comment on function flowmerce.access_sections() is
  'Flowmerce access roles: the sections a level can be set for. Settings is not one (owners and admins only).';

notify pgrst, 'reload schema';

commit;

select flowmerce.access_sections() as "sections";
