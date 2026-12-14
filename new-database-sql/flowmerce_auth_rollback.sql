-- =====================================================================================
-- Flowmerce · new database · UNDO flowmerce_auth.sql (Flowmerce's own sign-in table)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run.
--
-- Removes flowmerce.auth, flowmerce.auth_store, flowmerce.auth_history and their functions. This deletes every
-- Flowmerce-own login and its whole history, for good. Changes nothing else: access_role, member, my_access and
-- Supabase's shared sign-in store stay as they are.
--
-- Before running: switch Flowmerce back to Supabase sign-in (remove FLOWMERCE_SIGN_IN=flowmerce and recreate the
-- container), or nobody can sign in. While people or history exist it refuses, and says how many; to go ahead,
-- change 'no' to 'yes' on the line below and run again.
-- Written 2026-12-12.
-- =====================================================================================

begin;

set local flowmerce.confirm_remove_auth = 'no';

do $$
declare
  people  bigint := 0;
  lines   bigint := 0;
begin
  if to_regclass('flowmerce.auth') is not null then
    execute 'select count(*) from flowmerce.auth' into people;
  end if;
  if to_regclass('flowmerce.auth_history') is not null then
    execute 'select count(*) from flowmerce.auth_history' into lines;
  end if;
  if (people > 0 or lines > 0) and current_setting('flowmerce.confirm_remove_auth', true) <> 'yes' then
    raise exception 'flowmerce.auth holds % people and % history lines. Nothing was removed. To delete them for good, '
                    'set confirm_remove_auth to yes in this file and run again.', people, lines;
  end if;
end $$;

drop table if exists flowmerce.auth_history;
drop table if exists flowmerce.auth_store;
drop table if exists flowmerce.auth;
drop function if exists flowmerce.auth_write_history();
drop function if exists flowmerce.auth_store_write_history();
drop function if exists flowmerce.auth_keep_an_owner();
drop function if exists flowmerce.auth_refuse();
drop function if exists flowmerce.auth_actor();

notify pgrst, 'reload schema';

commit;

select 'flowmerce.auth left (must be 0)' as "what",
       count(*)::text as "value"
  from pg_class c join pg_namespace n on n.oid = c.relnamespace
 where n.nspname = 'flowmerce' and c.relname in ('auth', 'auth_store', 'auth_history');
