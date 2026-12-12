-- =====================================================================================
-- Flowmerce · new database · Access roles: Hidden / View only / Full per section, per named role
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner, 11 Dec 2026: "different login ids and passwords for different roles", very customisable. Example: the Meta
-- Ads team has Ads in full and Shipping view only; the Shipping team has Shipping in full and sees nothing else.
-- Decision record: Flowmerce/docs/decisions/0012-supabase-sign-in.md (team-logins branch).
--
-- Adds, and changes no existing row:
--   flowmerce.access_sections()    the list of sections, in ONE place: home, seo, shipping, cro, ads, creative.
--                                  A new section is one new entry there (and in Flowmerce's own list).
--   flowmerce.access_role          one row per named role ("Ads team", "Shipping team"): a level per section.
--                                  Levels: hidden, view, full.
--                                  A section left out of the list is hidden. Settings is not here: owners and
--                                  admins only.
--   flowmerce.member.access_role_id  optional: the person's named role (see below for an empty one).
--   flowmerce.my_access            three columns added AT THE END (existing readers are unaffected):
--                                  access_role_id, access_role_name, section_levels (the levels that apply).
--
-- How section_levels is worked out (one place, the view):
--   owner / admin                  every section full, whatever the named role or member.sections say (owner's
--                                  answer, 11 Dec 2026: "Owner / Admin: sees everything". Before this file an admin
--                                  could be limited by member.sections; that limit no longer applies once Flowmerce
--                                  reads section_levels)
--   with a named role              the role's levels; a person whose member.role is viewer gets "view" at most
--   anyone else without one        each section in member.sections at "full" ("view" for a viewer), and
--                                  Creative goes with Ads, as Flowmerce does today
-- member.role and member.sections stay the database's own rules (is_admin, can_edit) and are kept in step by
-- Flowmerce when it gives someone a named role. A named role in use cannot be deleted (the link refuses it).
-- Rules: everyone in the workspace may read the roles; only owners and admins may change them (same as member).
-- Written 2026-12-11. Run on the ERP project (Ridhi Apps) 2026-12-11 at the owner's request. Undo: access_roles_rollback.sql
-- =====================================================================================

begin;

-- ---------------------------------------------------------------- 1. the sections, and which levels are allowed
create or replace function flowmerce.access_sections()
returns text[]
language sql
immutable
set search_path to ''
as $$ select array['home', 'seo', 'shipping', 'cro', 'ads', 'creative']::text[]; $$;
comment on function flowmerce.access_sections() is
  'Flowmerce access roles: the sections a level can be set for. Settings is not one (owners and admins only).';

create or replace function flowmerce.section_levels_valid(p_levels jsonb)
returns boolean
language sql
immutable
set search_path to ''
as $$
  select jsonb_typeof(p_levels) = 'object'
     and not exists (
       -- SQL may evaluate this before the object test, and jsonb_each() raises on a list: hand it {} then.
       select 1 from jsonb_each(case when jsonb_typeof(p_levels) = 'object' then p_levels else '{}'::jsonb end) e
       where e.key <> all (flowmerce.access_sections())
          or jsonb_typeof(e.value) <> 'string'
          or (e.value #>> '{}') not in ('hidden', 'view', 'full'));
$$;
comment on function flowmerce.section_levels_valid(jsonb) is
  'Flowmerce access roles: true when every key is one of flowmerce.access_sections() and every value is hidden, '
  'view or full.';

-- my_access calls the first as the signed-in person and saving a role runs the second: say so, rather than rely on
-- the default that lets everyone call a new function.
grant execute on function flowmerce.access_sections(), flowmerce.section_levels_valid(jsonb)
  to authenticated, flowmerce_server, service_role;

-- ---------------------------------------------------------------- 2. the named roles
create table if not exists flowmerce.access_role (
  id             uuid not null default gen_random_uuid() primary key,
  workspace_id   uuid not null references flowmerce.workspace (id) on delete cascade,
  name           text not null check (length(btrim(name)) between 1 and 60),
  section_levels jsonb not null default '{}'::jsonb check (flowmerce.section_levels_valid(section_levels)),
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (workspace_id, id)
);
create unique index if not exists access_role_name_key on flowmerce.access_role (workspace_id, lower(btrim(name)));
comment on table flowmerce.access_role is
  'Flowmerce access roles (owner, 11 Dec 2026): a named role and its level per section. section_levels example: '
  '{"ads":"full","shipping":"view"}; a section left out is hidden.';

drop trigger if exists access_role_updated on flowmerce.access_role;
create trigger access_role_updated before update on flowmerce.access_role
  for each row execute function flowmerce.set_updated_at();
drop trigger if exists audit_access_role on flowmerce.access_role;
create trigger audit_access_role after insert or delete or update on flowmerce.access_role
  for each row execute function flowmerce.audit_row();

alter table flowmerce.access_role enable row level security;
drop policy if exists read_own on flowmerce.access_role;
create policy read_own on flowmerce.access_role for select to authenticated, flowmerce_server
  using (flowmerce.is_member(workspace_id));
drop policy if exists write_admin on flowmerce.access_role;
create policy write_admin on flowmerce.access_role for all to authenticated, flowmerce_server
  using (flowmerce.is_admin(workspace_id)) with check (flowmerce.is_admin(workspace_id));
-- Start from nothing, then give exactly these (TRUNCATE ignores row rules, so nobody but the owner gets it).
revoke all on flowmerce.access_role from public, anon, authenticated, flowmerce_server, service_role;
grant select, insert, update, delete on flowmerce.access_role to authenticated, flowmerce_server;
grant select, insert, update, delete on flowmerce.access_role to service_role;

-- ---------------------------------------------------------------- 3. each person's named role (optional)
alter table flowmerce.member add column if not exists access_role_id uuid;
do $$
begin
  if not exists (select 1 from pg_constraint
                 where conrelid = 'flowmerce.member'::regclass and conname = 'member_access_role_fkey') then
    alter table flowmerce.member
      add constraint member_access_role_fkey foreign key (workspace_id, access_role_id)
      references flowmerce.access_role (workspace_id, id);  -- a role in use cannot be deleted
  end if;
end $$;
create index if not exists member_access_role_idx on flowmerce.member (workspace_id, access_role_id)
  where access_role_id is not null;
comment on column flowmerce.member.access_role_id is
  'Flowmerce access role (flowmerce.access_role). Empty = levels from member.sections, as before 11 Dec 2026.';

-- ---------------------------------------------------------------- 4. what may I open: three columns added at the end
create or replace view flowmerce.my_access with (security_invoker = true) as
select m.workspace_id,
       w.name as workspace_name,
       m.role,
       m.title,
       m.can_see_costs,
       m.sections,
       s.id as store_id,
       s.code as store,
       s.name as store_name,
       m.access_role_id,
       r.name as access_role_name,
       case
         when m.role in ('owner', 'admin') then
           (select jsonb_object_agg(x.section, 'full') from unnest(flowmerce.access_sections()) as x(section))
         when r.id is not null then
           coalesce((select jsonb_object_agg(e.key,
                              case when m.role = 'viewer' and (e.value #>> '{}') = 'full' then 'view'
                                   else e.value #>> '{}' end)
                     from jsonb_each(r.section_levels) e), '{}'::jsonb)
         else
           coalesce((select jsonb_object_agg(x.section, case when m.role = 'viewer' then 'view' else 'full' end)
                     from (select unnest(m.sections) as section
                           union
                           select 'creative' where 'ads' = any (m.sections)) x
                     where x.section = any (flowmerce.access_sections())), '{}'::jsonb)
       end as section_levels
  from flowmerce.member m
  join flowmerce.workspace w on w.id = m.workspace_id
  join flowmerce.store s on s.workspace_id = m.workspace_id
  left join flowmerce.access_role r on r.workspace_id = m.workspace_id and r.id = m.access_role_id
 where m.user_id = auth.uid()
   and m.is_active
   and (m.all_stores or exists (select 1 from flowmerce.member_store ms
                                where ms.workspace_id = m.workspace_id
                                  and ms.user_id = m.user_id
                                  and ms.store_id = s.id));

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'access_role table' as "what", count(*)::text as "value" from flowmerce.access_role
union all
select 'people with a named role', count(*)::text from flowmerce.member where access_role_id is not null
union all
select 'my_access columns', count(*)::text from information_schema.columns
 where table_schema = 'flowmerce' and table_name = 'my_access';
