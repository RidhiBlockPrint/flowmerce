-- =====================================================================================
-- Flowmerce · new database · Access roles: a named role's levels apply as they are (choice A)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once. Needs access_roles.sql.
--
-- Owner, 11 Dec 2026, choice A: team members are "viewer" in member.role, so the database's own rules (can_edit)
-- let nobody but owners and admins change data directly in Supabase; Flowmerce's server checks each person's levels
-- and makes the changes. access_roles.sql capped a viewer's named role at "view", which under choice A would cap
-- every team member. This file changes only that: with a named role, its levels apply as they are.
--   owner / admin                  every section full (unchanged)
--   with a named role              the role's levels, as they are (was: capped at "view" for a viewer)
--   anyone else without one        each section in member.sections at "full" ("view" for a viewer), Creative with
--                                  Ads (unchanged)
-- Only flowmerce.my_access changes: same 12 columns, same names and types, same grants and security_invoker.
-- Written 2026-12-11. Run on the ERP project (Ridhi Apps) on 2026-12-11 at the owner's request. Undo: access_roles_named_role_wins_rollback.sql
-- =====================================================================================

begin;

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
           r.section_levels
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

-- ---------------------------------------------------------------- report: should show 12 columns
select 'my_access columns' as "what", count(*)::text as "value" from information_schema.columns
 where table_schema = 'flowmerce' and table_name = 'my_access';
