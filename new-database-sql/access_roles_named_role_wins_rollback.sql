-- =====================================================================================
-- Flowmerce · new database · UNDO access_roles_named_role_wins.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts flowmerce.my_access back as access_roles.sql made it: a viewer's named role is capped at "view" again. Under
-- choice A (team members are "viewer" in the database) that caps every team member at view only, so switch Flowmerce's
-- Supabase sign-in off first or expect nobody but owners and admins to change anything. Same columns and grants.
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
