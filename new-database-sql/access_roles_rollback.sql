-- =====================================================================================
-- Flowmerce · new database · UNDO access_roles.sql
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. One transaction: all or nothing.
--
-- Puts flowmerce.my_access back exactly as it was before 11 Dec 2026 (same columns, security_invoker, same grants),
-- removes member.access_role_id, and drops flowmerce.access_role with every role in it and the two helper functions.
-- Which named role each person had is lost; their member.role and member.sections stay, so everyone keeps the access those give. Copy the roles
-- out first if they are wanted:
--   select * from flowmerce.access_role;
--   select user_id, access_role_id from flowmerce.member where access_role_id is not null;
-- Switch Supabase sign-in off in Flowmerce first (leave out FLOWMERCE_SUPABASE_URL / FLOWMERCE_SUPABASE_KEY).
-- =====================================================================================

begin;

drop view if exists flowmerce.my_access;
create view flowmerce.my_access with (security_invoker = true) as
select m.workspace_id,
       w.name as workspace_name,
       m.role,
       m.title,
       m.can_see_costs,
       m.sections,
       s.id as store_id,
       s.code as store,
       s.name as store_name
  from flowmerce.member m
  join flowmerce.workspace w on w.id = m.workspace_id
  join flowmerce.store s on s.workspace_id = m.workspace_id
 where m.user_id = auth.uid()
   and m.is_active
   and (m.all_stores or exists (select 1 from flowmerce.member_store ms
                                where ms.workspace_id = m.workspace_id
                                  and ms.user_id = m.user_id
                                  and ms.store_id = s.id));
-- Exactly the grants read from the live view on 11 Dec 2026 (it had no comments then, so none are lost).
revoke all on flowmerce.my_access from public, anon, authenticated, flowmerce_server, service_role;
grant select on flowmerce.my_access to authenticated, flowmerce_server;
grant select, insert, update, delete on flowmerce.my_access to service_role;

alter table flowmerce.member drop constraint if exists member_access_role_fkey;
drop index if exists flowmerce.member_access_role_idx;
alter table flowmerce.member drop column if exists access_role_id;

drop table if exists flowmerce.access_role;
drop function if exists flowmerce.section_levels_valid(jsonb);
drop function if exists flowmerce.access_sections();

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: should show 9 columns and no access_role
select 'my_access columns' as "what", count(*)::text as "value" from information_schema.columns
 where table_schema = 'flowmerce' and table_name = 'my_access'
union all
select 'access_role table still there', count(*)::text from information_schema.tables
 where table_schema = 'flowmerce' and table_name = 'access_role';
