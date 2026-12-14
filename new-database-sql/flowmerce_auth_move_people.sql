-- =====================================================================================
-- Flowmerce · new database · step 4 of Flowmerce's own sign-in: move the owner and admin across
-- Run in Supabase → SQL Editor, ONE PART AT A TIME, in order. Needs flowmerce_auth.sql (step 1).
--
-- Owner, 12 Dec 2026 (ADR 0014): the active owners and admins of today's Supabase people list (flowmerce.member,
-- their emails in auth.users) get a row in flowmerce.auth with the same workspace, role and brands, and no password.
-- Other team members are not moved: after the switch they are added again on Settings → Team.
-- Nothing reads flowmerce.auth until FLOWMERCE_SIGN_IN is switched on (step 6), so today's sign-in is unchanged.
--
-- After the switch: the owner signs in once with the owner key (it works only while no owner has a password) and
-- chooses a password; an admin signs in after the owner resets their password on Settings → Team.
--
-- Safe to run more than once: a person already in flowmerce.auth (same email or same old sign-in) is skipped, and
-- so is a brand link already there. Each moved row keeps its old Supabase sign-in id in moved_from_user_id.
-- The table's own triggers write an "added" history line per person (and "store_added" per brand link).
--
-- Way back: flowmerce.auth never deletes a person and never lets the last owner be switched off, so these rows
-- are not removed one by one. Before the switch is on they are harmless (nothing reads them). To remove them, run
-- flowmerce_auth_rollback.sql (removes the whole sign-in table) and then flowmerce_auth.sql again.
-- Written 2026-12-12. Parts 1-3 run on the ERP project (Ridhi Apps) on 2026-12-12 at the owner's request:
-- 2 people moved (1 owner, 1 admin), no password, 2 "added" history lines; flowmerce.member left as it was.
-- =====================================================================================


-- ---------------------------------------------------------------- PART 1. dry run (read-only: counts only)
with moving as (
  select m.workspace_id, m.user_id, m.role, m.all_stores, m.display_name,
         lower(btrim(u.email)) as email
    from flowmerce.member m
    join auth.users u on u.id = m.user_id
   where m.role in ('owner', 'admin') and m.is_active
)
select
  (select count(*) from moving)                                             as people_to_move,
  (select count(*) from moving where role = 'owner')                        as owners,
  (select count(*) from moving where role = 'admin')                        as admins,
  (select count(*) from moving where not all_stores)                        as with_picked_brands,
  (select count(*) from flowmerce.member_store ms
     join moving mv on mv.user_id = ms.user_id and mv.workspace_id = ms.workspace_id
    where not mv.all_stores)                                                as brand_links_to_copy,
  (select count(*) from moving mv
    where exists (select 1 from flowmerce.auth a
                   where a.email = mv.email or a.moved_from_user_id = mv.user_id)) as already_moved,
  (select count(*) from moving
    where email is null or email !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$')            as bad_email,
  (select count(*) from moving
    where length(btrim(display_name)) not between 1 and 80)                 as bad_name,
  (select count(*) from (select email from moving group by email having count(*) > 1) d) as same_email_twice,
  (select count(*) from flowmerce.member m
    where m.is_active and m.role not in ('owner', 'admin'))                 as members_left_on_supabase,
  (select count(*) from flowmerce.auth)                                     as people_in_new_table_now;


-- ---------------------------------------------------------------- PART 2. the move (run only after the owner's yes)
begin;

insert into flowmerce.auth
  (workspace_id, email, name, role, access_role_id, all_stores,
   password_hash, must_change_password, is_active, moved_from_user_id)
select m.workspace_id, lower(btrim(u.email)), btrim(m.display_name), m.role, null, m.all_stores,
       null, true, true, m.user_id
  from flowmerce.member m
  join auth.users u on u.id = m.user_id
 where m.role in ('owner', 'admin') and m.is_active
 order by m.created_at
on conflict do nothing;

insert into flowmerce.auth_store (auth_id, store_id)
select a.id, ms.store_id
  from flowmerce.auth a
  join flowmerce.member_store ms on ms.user_id = a.moved_from_user_id and ms.workspace_id = a.workspace_id
 where not a.all_stores
on conflict do nothing;

commit;


-- ---------------------------------------------------------------- PART 3. check (read-only)
select
  count(*) filter (where moved_from_user_id is not null)                    as moved_people,
  count(*) filter (where moved_from_user_id is not null and role = 'owner') as owners,
  count(*) filter (where moved_from_user_id is not null and role = 'admin') as admins,
  count(*) filter (where password_hash is not null)                         as with_a_password,
  count(*) filter (where must_change_password)                              as must_choose_a_password,
  (select count(*) from flowmerce.auth_store)                               as brand_links,
  (select count(*) from flowmerce.auth_history where event = 'added')       as history_added_lines
  from flowmerce.auth;
